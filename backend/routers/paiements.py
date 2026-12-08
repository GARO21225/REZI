"""
Paiements Mobile Money.

Règles de sécurité (voir docs/audit/REZI_SECURITE.md, S2-S4) :
  - une confirmation ne vient QUE de l'opérateur : webhook authentifié (signature Wave,
    jeton de notification Orange) ou vérification serveur-à-serveur (MTN, Wave) ;
  - un webhook d'un opérateur non configuré est refusé (403) et ne modifie rien ;
  - le montant confirmé doit être celui attendu ; un paiement définitif (confirmé, échoué,
    remboursé) n'est plus jamais modifié par un webhook ou une vérification (idempotence) ;
  - un paiement simulé (PAYMENT_MODE=simulation, interdit en production) est marqué `simule`.
"""
import json
import logging
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models.paiement import Paiement, StatutPaiement, OperateurMobile, STATUTS_FINAUX
from models.reservation import Reservation, StatutReservation
from models.user import User
from routers.auth import get_current_user
from services import mobile_money
from services.mobile_money import calculer_frais, generer_reference, OperateurIndisponible
from services.notifications import notifier
from services.audit import journaliser
from services.devises import en_xof
from decimal import Decimal

logger = logging.getLogger("rezi.paiements")

router = APIRouter()

NOMS_OPERATEURS = {
    "orange_money": "Orange Money",
    "mtn_momo": "MTN MoMo",
    "wave": "Wave",
    "moov_money": "Moov Money",
}


class InitierPaiementRequest(BaseModel):
    reservation_id: int
    operateur: OperateurMobile
    numero_telephone: str


def _numero_valide(numero: str) -> str:
    n = re.sub(r"[\s.\-]", "", numero or "")
    if not re.fullmatch(r"\+?\d{8,15}", n):
        raise HTTPException(400, "Numéro de téléphone invalide")
    return n


def _paiement_dict(p: Paiement) -> dict:
    return {
        "paiement_id": p.id,
        "id": p.id,  # compatibilité avec l'ancien site web
        "statut": p.statut,
        "reference": p.reference_interne,
        "reference_interne": p.reference_interne,
        "montant": p.montant,
        "frais": p.montant_frais,
        "montant_total": p.montant_total,
        "devise": "FCFA" if (p.devise or "XOF") == "XOF" else p.devise,
        "operateur": p.operateur,
        "simule": bool(p.simule),
        "montant_origine": p.montant_origine, "devise_origine": p.devise_origine, "taux_change": p.taux_change,
        "message_statut": p.message_statut,
        "confirmed_at": p.confirmed_at,
        "reservation_id": p.reservation_id,
        "reservation_statut": p.reservation.statut if p.reservation else None,
    }


def appliquer_statut(db: Session, paiement: Paiement, statut: str, montant=None, source: str = "") -> bool:
    """Applique un statut venant de l'opérateur. Renvoie True si le paiement a changé."""
    if paiement.statut in STATUTS_FINAUX:
        return False  # définitif : rejeu ignoré
    if statut == StatutPaiement.confirme.value:
        if montant is not None:
            try:
                recu = int(float(montant))
            except (TypeError, ValueError):
                recu = None
            if recu != int(paiement.montant_total):
                logger.error("Paiement %s : montant reçu %r ≠ attendu %s (%s) — non confirmé",
                             paiement.id, montant, paiement.montant_total, source)
                paiement.message_statut = "Montant reçu différent du montant attendu : vérification manuelle requise"
                db.commit()
                journaliser(db, None, "paiement.montant_incoherent", "paiement", paiement.id,
                            {"recu": str(montant), "attendu": str(paiement.montant_total), "source": source})
                return False
        journaliser(db, None, "paiement.confirme", "paiement", paiement.id,
                    {"montant_total": str(paiement.montant_total), "source": source, "simule": bool(paiement.simule)})
        paiement.statut = StatutPaiement.confirme.value
        paiement.confirmed_at = datetime.now(timezone.utc)
        paiement.message_statut = f"Paiement confirmé ({source})" if source else "Paiement confirmé"
        reservation = paiement.reservation
        if reservation and reservation.statut in (StatutReservation.en_attente, StatutReservation.confirmee):
            reservation.statut = StatutReservation.confirmee
        db.commit()
        montant = f"{int(paiement.montant_total):,}".replace(",", " ")
        donnees = {"reservation_id": paiement.reservation_id, "paiement_id": paiement.id}
        test = " (paiement de TEST)" if paiement.simule else ""
        notifier(db, paiement.usager_id, "paiement_recu", "Paiement confirmé" + test,
                 f"{montant} FCFA — réservation #{paiement.reservation_id} confirmée", action="reservation", donnees=donnees)
        if reservation:
            from models.residence import Residence
            res = db.query(Residence).filter(Residence.id == reservation.residence_id).first()
            if res:
                notifier(db, res.proprietaire_id, "paiement_recu", "Paiement reçu" + test,
                         f"{montant} FCFA pour « {res.titre} »", action="reservation", donnees=donnees)
        return True
    if statut == StatutPaiement.echoue.value:
        paiement.statut = StatutPaiement.echoue.value
        paiement.message_statut = "Paiement refusé ou annulé par l'opérateur"
        db.commit()
        return True
    return False


@router.get("/operateurs")
def operateurs_disponibles():
    """Opérateurs utilisables maintenant (les clients n'affichent que ceux-là)."""
    return {
        "mode": settings.PAYMENT_MODE,
        "operateurs": [
            {"id": op, "nom": nom, "disponible": mobile_money.operateur_disponible(op),
             "frais": mobile_money.FRAIS_OPERATEURS.get(op)}
            for op, nom in NOMS_OPERATEURS.items()
        ],
    }


@router.post("/initier")
async def initier_paiement(
    data: InitierPaiementRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Initie un paiement Mobile Money pour une réservation"""
    numero = _numero_valide(data.numero_telephone)
    operateur = data.operateur.value

    reservation = db.query(Reservation).filter(
        Reservation.id == data.reservation_id,
        Reservation.usager_id == current_user.id
    ).with_for_update().first()
    if not reservation:
        raise HTTPException(status_code=404, detail="Réservation introuvable")
    if reservation.statut not in (StatutReservation.en_attente, StatutReservation.confirmee):
        raise HTTPException(status_code=400, detail="Cette réservation ne peut plus être payée")

    deja = db.query(Paiement).filter(
        Paiement.reservation_id == data.reservation_id,
        Paiement.statut == StatutPaiement.confirme.value
    ).first()
    if deja:
        raise HTTPException(status_code=400, detail="Cette réservation est déjà payée")

    if not mobile_money.operateur_disponible(operateur):
        raise HTTPException(503, f"Le paiement {NOMS_OPERATEURS[operateur]} n'est pas disponible pour le moment")

    # Paiement Mobile Money toujours en XOF : conversion au taux saisi par l'admin si besoin.
    devise_origine = (reservation.devise or "XOF").upper()
    montant_origine = Decimal(reservation.prix_total)
    montant, taux = en_xof(db, montant_origine, devise_origine)
    frais = calculer_frais(montant, operateur)
    montant_total = montant + frais
    reference = generer_reference()
    description = f"REZI - Réservation #{reservation.id}"

    try:
        resultat = await mobile_money.initier(operateur, numero, montant_total, reference, description)
    except OperateurIndisponible:
        raise HTTPException(503, f"Le paiement {NOMS_OPERATEURS[operateur]} n'est pas disponible pour le moment")
    if not resultat.get("succes"):
        raise HTTPException(status_code=502, detail=resultat.get("message", "Échec d'initialisation du paiement"))

    paiement = Paiement(
        reservation_id=reservation.id,
        usager_id=current_user.id,
        montant=montant,
        montant_frais=frais,
        montant_total=montant_total,
        devise=settings.PAIEMENT_DEVISE,
        montant_origine=montant_origine if devise_origine != "XOF" else None,
        devise_origine=devise_origine if devise_origine != "XOF" else None,
        taux_change=taux if devise_origine != "XOF" else None,
        operateur=operateur,
        numero_telephone=numero,
        reference_externe=resultat.get("reference_externe"),
        reference_interne=reference,
        jeton_notification=resultat.get("jeton_notification"),
        simule=bool(resultat.get("simule")),
        statut=StatutPaiement.initie.value,
        message_statut=resultat.get("message", "Paiement initié"),
    )
    db.add(paiement)
    db.commit()
    db.refresh(paiement)

    return {
        **_paiement_dict(paiement),
        "message": resultat.get("message"),
        "payment_url": resultat.get("payment_url"),
        "wave_launch_url": resultat.get("wave_launch_url"),
        "instruction": _get_instruction(operateur, numero, montant_total),
    }


def _get_instruction(operateur: str, numero: str, montant: float) -> str:
    montant_str = f"{int(montant):,}".replace(",", " ")
    instructions = {
        "orange_money": f"Ouvrez le lien de paiement Orange Money et validez {montant_str} FCFA",
        "mtn_momo": f"Vous allez recevoir une demande MoMo sur le {numero}. Entrez votre code PIN pour valider {montant_str} FCFA",
        "wave": f"Ouvrez l'application Wave et confirmez le paiement de {montant_str} FCFA",
        "moov_money": f"Validez {montant_str} FCFA sur votre téléphone Moov ({numero})",
    }
    return instructions.get(operateur, "Suivez les instructions sur votre téléphone")


async def _verifier(paiement_id: int, current_user: User, db: Session) -> dict:
    paiement = db.query(Paiement).filter(
        Paiement.id == paiement_id,
        Paiement.usager_id == current_user.id
    ).first()
    if not paiement:
        raise HTTPException(status_code=404, detail="Paiement introuvable")
    if paiement.statut not in STATUTS_FINAUX:
        resultat = await mobile_money.verifier_statut_paiement(
            paiement.operateur, paiement.reference_externe, simule=bool(paiement.simule)
        )
        appliquer_statut(db, paiement, resultat.get("statut"), resultat.get("montant"),
                         source="simulation" if resultat.get("simule") else "vérification opérateur")
        db.refresh(paiement)
    return _paiement_dict(paiement)


@router.post("/verifier/{paiement_id}")
async def verifier_paiement(paiement_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Vérifie le statut d'un paiement en cours auprès de l'opérateur"""
    return await _verifier(paiement_id, current_user, db)


@router.get("/{paiement_id}/statut")
async def statut_paiement(paiement_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Même chose en GET (utilisé par le site web et l'application pour le suivi)."""
    return await _verifier(paiement_id, current_user, db)


def _refuser_webhook(operateur: str):
    if settings.PAYMENT_MODE != "live" or not settings.operateurs_configures().get(operateur):
        raise HTTPException(403, "Webhook refusé : opérateur non configuré")


@router.post("/webhook/orange")
async def webhook_orange(request: Request, db: Session = Depends(get_db)):
    """Notification Orange Money : authentifiée par le `notif_token` reçu à l'initiation."""
    _refuser_webhook("orange_money")
    body = await request.json()
    jeton = body.get("notif_token")
    if not jeton:
        raise HTTPException(403, "Notification non authentifiée")
    paiement = db.query(Paiement).filter(
        Paiement.jeton_notification == jeton, Paiement.operateur == "orange_money"
    ).with_for_update().first()
    if not paiement:
        raise HTTPException(403, "Notification non authentifiée")
    paiement.callback_recu = json.dumps(body)[:4000]
    statut = (body.get("status") or "").upper()
    if statut == "SUCCESS":
        appliquer_statut(db, paiement, StatutPaiement.confirme.value, source="notification Orange")
    elif statut in ("FAILED", "EXPIRED"):
        appliquer_statut(db, paiement, StatutPaiement.echoue.value, source="notification Orange")
    else:
        db.commit()
    return {"status": "ok"}


@router.post("/webhook/mtn")
async def webhook_mtn(request: Request, db: Session = Depends(get_db)):
    """Rappel MTN : non signé par MTN, il ne sert que de signal. Le statut est TOUJOURS
    relu auprès de l'API MTN avant toute confirmation."""
    _refuser_webhook("mtn_momo")
    body = await request.json()
    ref = body.get("referenceId") or body.get("financialTransactionId")
    externe = body.get("externalId")
    q = db.query(Paiement).filter(Paiement.operateur == "mtn_momo")
    paiement = None
    if ref:
        paiement = q.filter(Paiement.reference_externe == ref).with_for_update().first()
    if not paiement and externe:
        paiement = q.filter(Paiement.reference_interne == externe).with_for_update().first()
    if paiement and paiement.statut not in STATUTS_FINAUX:
        paiement.callback_recu = json.dumps(body)[:4000]
        verif = await mobile_money.statut_mtn(paiement.reference_externe)
        appliquer_statut(db, paiement, verif.get("statut"), verif.get("montant"), source="vérification MTN")
    return {"status": "ok"}


@router.post("/webhook/wave")
async def webhook_wave(request: Request, db: Session = Depends(get_db)):
    """Webhook Wave : signature HMAC vérifiée sur le corps brut."""
    _refuser_webhook("wave")
    brut = await request.body()
    if not mobile_money.signature_wave_valide(brut, request.headers.get("Wave-Signature", "")):
        raise HTTPException(403, "Signature invalide")
    body = json.loads(brut or b"{}")
    donnees = body.get("data") or body
    client_ref = donnees.get("client_reference")
    if not client_ref:
        return {"status": "ignored"}
    paiement = db.query(Paiement).filter(
        Paiement.reference_interne == client_ref, Paiement.operateur == "wave"
    ).with_for_update().first()
    if not paiement:
        return {"status": "ignored"}
    paiement.callback_recu = json.dumps(body)[:4000]
    if (donnees.get("currency") or settings.PAIEMENT_DEVISE) != (paiement.devise or settings.PAIEMENT_DEVISE):
        paiement.message_statut = "Devise reçue différente : vérification manuelle requise"
        db.commit()
        return {"status": "ok"}
    if donnees.get("payment_status") == "succeeded":
        appliquer_statut(db, paiement, StatutPaiement.confirme.value, donnees.get("amount"), source="webhook Wave")
    elif donnees.get("payment_status") == "cancelled" or body.get("type") == "checkout.session.payment_failed":
        appliquer_statut(db, paiement, StatutPaiement.echoue.value, source="webhook Wave")
    else:
        db.commit()
    return {"status": "ok"}


@router.get("/mes-paiements")
def mes_paiements(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    paiements = db.query(Paiement).filter(Paiement.usager_id == current_user.id).order_by(Paiement.created_at.desc()).all()
    return [_paiement_dict(p) for p in paiements]


@router.post("/rembourser/{paiement_id}")
async def rembourser(
    paiement_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Admin : enregistre un remboursement. AUCUN remboursement n'est envoyé à l'opérateur :
    il doit être effectué manuellement depuis l'espace marchand."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin requis")
    paiement = db.query(Paiement).filter(Paiement.id == paiement_id).with_for_update().first()
    if not paiement or paiement.statut != StatutPaiement.confirme.value:
        raise HTTPException(status_code=400, detail="Paiement non remboursable")
    journaliser(db, current_user, "paiement.rembourse", "paiement", paiement.id, {"montant_total": str(paiement.montant_total)})
    paiement.statut = StatutPaiement.rembourse.value
    paiement.message_statut = f"Remboursement enregistré par l'admin #{current_user.id} (à effectuer manuellement chez l'opérateur)"
    if paiement.reservation:
        paiement.reservation.statut = StatutReservation.annulee
    db.commit()
    return {"message": f"Remboursement de {int(paiement.montant_total)} FCFA enregistré. "
                       "Il doit être effectué manuellement depuis l'espace marchand de l'opérateur."}
