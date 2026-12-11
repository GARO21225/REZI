"""
API de gestion locative : /api/location

Droits :
  - gestion (créer un bail, encaisser, résilier) : admin REZI, bailleur, créateur du bail,
    membres habilités de l'organisation gestionnaire, ou toute personne qui peut modifier le bien ;
  - lecture : les mêmes + le locataire (son bail, ses échéances, ses quittances).
"""
import html
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator
from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from modules.biens.models import Bien
from modules.biens.routes import peut_modifier
from modules.commun import Montant
from modules.location import echeancier as ech
from modules.location.models import Bail, Echeance, Encaissement, MODES_PAIEMENT
from modules.organisations.acces import GESTION, exiger, organisations_de, role_dans
from modules.organisations.models import Organisation
from routers.auth import get_current_active_user
from services import idempotence
from services.audit import journaliser
from services.notifications import notifier

router = APIRouter()
DEVISES = ("XOF", "EUR", "USD")


# ══ Droits ══
def gestionnaire(db: Session, user: User, bail: Bail) -> bool:
    if user.role == "admin" or user.id in (bail.bailleur_user_id, bail.cree_par):
        return True
    if bail.organisation_id and role_dans(db, user, bail.organisation_id) in GESTION:
        return True
    b = db.query(Bien).filter(Bien.id == bail.bien_id).first()
    return bool(b and peut_modifier(db, user, b))


def _bail(db: Session, bail_id: int, user: User, gestion: bool = False) -> Bail:
    b = db.query(Bail).filter(Bail.id == bail_id).first()
    if not b:
        raise HTTPException(404, "Bail introuvable")
    if gestionnaire(db, user, b):
        return b
    if not gestion and b.locataire_user_id == user.id:
        return b
    raise HTTPException(403 if b.locataire_user_id == user.id else 404,
                        "Action réservée au bailleur ou à son gestionnaire" if b.locataire_user_id == user.id else "Bail introuvable")


# ══ Schémas ══
class BailIn(BaseModel):
    bien_id: int
    organisation_id: Optional[int] = None
    bailleur_user_id: Optional[int] = None
    bailleur_nom: Optional[str] = Field(None, max_length=200)
    locataire_email: Optional[EmailStr] = None        # rattache le compte REZI du locataire s'il existe
    locataire_nom: str = Field(..., min_length=2, max_length=200)
    locataire_telephone: Optional[str] = Field(None, max_length=40)
    loyer_mensuel: Montant = Field(..., gt=0)
    charges_mensuelles: Montant = Field(Decimal(0), ge=0)
    devise: str = "XOF"
    depot_garantie: Optional[Montant] = Field(None, ge=0)
    date_debut: date
    date_fin: Optional[date] = None
    jour_echeance: int = Field(5, ge=1, le=28)
    notes: Optional[str] = Field(None, max_length=5000)

    @model_validator(mode="after")
    def _coherent(self):
        if self.devise not in DEVISES:
            raise ValueError(f"devise : {', '.join(DEVISES)}")
        if self.date_fin and self.date_fin < self.date_debut:
            raise ValueError("La fin du bail doit suivre son début")
        return self


class EcheanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    periode: date
    debut: date
    fin: date
    date_limite: date
    loyer: Montant
    charges: Montant
    montant_du: Montant = Decimal(0)
    montant_paye: Montant
    reste: Montant = Decimal(0)
    statut: str = ""
    quittance_numero: Optional[str] = None


def _echeance_out(e: Echeance) -> EcheanceOut:
    o = EcheanceOut.model_validate(e)
    o.montant_du, o.reste, o.statut = ech.du(e), max(ech.reste(e), Decimal(0)), ech.statut(e)
    return o


class BailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reference: Optional[str] = None
    bien_id: int
    organisation_id: Optional[int] = None
    bailleur_user_id: Optional[int] = None
    bailleur_nom: str
    locataire_user_id: Optional[int] = None
    locataire_nom: str
    locataire_telephone: Optional[str] = None
    locataire_email: Optional[str] = None
    loyer_mensuel: Montant
    charges_mensuelles: Montant
    devise: str
    depot_garantie: Optional[Montant] = None
    date_debut: date
    date_fin: Optional[date] = None
    jour_echeance: int
    statut: str
    motif_resiliation: Optional[str] = None
    created_at: Optional[datetime] = None


def _soldes(echeances):
    du = sum((ech.du(e) for e in echeances), Decimal(0))
    paye = sum((Decimal(e.montant_paye) for e in echeances), Decimal(0))
    retard = [e for e in echeances if ech.statut(e) == "en_retard"]
    return {"total_du": du, "total_paye": paye, "impaye": max(du - paye, Decimal(0)),
            "echeances_en_retard": len(retard), "montant_en_retard": sum((ech.reste(e) for e in retard), Decimal(0))}


def _num(v: Decimal):
    return int(v) if v == v.to_integral_value() else float(v)


# ══ Baux ══
@router.post("/baux")
def creer_bail(data: BailIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    existant = idempotence.deja_cree(db, request, user.id, "bail")
    if existant:
        return detail_bail(existant, user, db)
    bien = db.query(Bien).filter(Bien.id == data.bien_id).first()
    if not bien:
        raise HTTPException(404, "Bien introuvable")
    if data.organisation_id:
        exiger(db, user, data.organisation_id, roles=GESTION)
    elif not peut_modifier(db, user, bien):
        raise HTTPException(403, "Seul le propriétaire du bien ou son gestionnaire peut établir un bail")
    if bien.mode not in ("location", "vente_location"):
        raise HTTPException(400, "Ce bien n'est pas proposé à la location (mode du bien)")
    actif = db.query(Bail).filter(Bail.bien_id == bien.id, Bail.statut == "actif").first()
    if actif and (actif.date_fin is None or actif.date_fin >= data.date_debut):
        raise HTTPException(400, f"Le bien a déjà un bail en cours ({actif.reference})")

    bailleur_id = data.bailleur_user_id or bien.proprietaire_user_id
    bailleur = db.query(User).filter(User.id == bailleur_id).first() if bailleur_id else None
    if data.bailleur_user_id and not bailleur:
        raise HTTPException(400, "Bailleur introuvable")
    org = db.query(Organisation).filter(Organisation.id == data.organisation_id).first() if data.organisation_id else None
    bailleur_nom = (data.bailleur_nom or (f"{bailleur.prenom} {bailleur.nom}" if bailleur else "")
                    or (org.nom if org else "")).strip()
    if not bailleur_nom:
        raise HTTPException(400, "Indiquez le nom du bailleur (il figure sur les quittances)")
    locataire = db.query(User).filter(User.email == data.locataire_email).first() if data.locataire_email else None

    n = db.execute(text("SELECT nextval('baux_reference_seq')")).scalar()
    b = Bail(reference=f"BL-{date.today():%Y}-{n:06d}", bien_id=bien.id, organisation_id=data.organisation_id,
             bailleur_user_id=bailleur.id if bailleur else None, bailleur_nom=bailleur_nom[:200],
             locataire_user_id=locataire.id if locataire else None, locataire_nom=data.locataire_nom.strip(),
             locataire_telephone=data.locataire_telephone, locataire_email=data.locataire_email,
             loyer_mensuel=data.loyer_mensuel, charges_mensuelles=data.charges_mensuelles, devise=data.devise,
             depot_garantie=data.depot_garantie, date_debut=data.date_debut, date_fin=data.date_fin,
             jour_echeance=data.jour_echeance, notes=data.notes, cree_par=user.id)
    db.add(b)
    db.flush()
    if not idempotence.memoriser(db, request, user.id, "bail", b.id):
        db.rollback()
        return detail_bail(idempotence.deja_cree(db, request, user.id, "bail"), user, db)
    if bien.statut in ("brouillon", "disponible", "sous_mandat", "sous_offre", "en_transaction") \
            and data.date_debut <= date.today():
        bien.statut = "loue"
    ech.generer(db, b)
    db.commit()
    journaliser(db, user, "bail.cree", "bail", b.id, {"reference": b.reference, "bien_id": bien.id,
                                                      "loyer": str(b.loyer_mensuel), "devise": b.devise}, request)
    if locataire:
        notifier(db, locataire.id, "location", "Bail enregistré",
                 f"{bien.titre} — loyer {_num(Decimal(b.loyer_mensuel))} {b.devise}/mois", action="location",
                 donnees={"bail_id": b.id})
    return detail_bail(b.id, user, db)


@router.get("/baux")
def lister_baux(organisation_id: Optional[int] = None, statut: Optional[str] = None,
                user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Baux que je gère (bailleur, créateur, organisation) et baux dont je suis locataire."""
    q = db.query(Bail)
    if organisation_id:
        exiger(db, user, organisation_id, roles=GESTION + ("lecteur",))
        q = q.filter(Bail.organisation_id == organisation_id)
    elif user.role != "admin":
        orgs = organisations_de(db, user)
        mes_biens = db.query(Bien.id).filter(or_(Bien.proprietaire_user_id == user.id, Bien.cree_par == user.id))
        q = q.filter(or_(Bail.bailleur_user_id == user.id, Bail.cree_par == user.id, Bail.locataire_user_id == user.id,
                         Bail.bien_id.in_(mes_biens), Bail.organisation_id.in_(orgs) if orgs else False))
    if statut:
        q = q.filter(Bail.statut == statut)
    baux = q.order_by(Bail.id.desc()).limit(1000).all()
    for b in baux:
        ech.generer(db, b)
    db.commit()
    biens = {x.id: x for x in db.query(Bien).filter(Bien.id.in_({b.bien_id for b in baux})).all()} if baux else {}
    sortie = []
    for b in baux:
        echeances = db.query(Echeance).filter(Echeance.bail_id == b.id).all()
        s = _soldes(echeances)
        sortie.append({**BailOut.model_validate(b).model_dump(mode="json"),
                       "bien_titre": biens[b.bien_id].titre if b.bien_id in biens else None,
                       "je_gere": gestionnaire(db, user, b),
                       "impaye": _num(s["impaye"]), "echeances_en_retard": s["echeances_en_retard"]})
    return sortie


@router.get("/baux/{bail_id}")
def detail_bail(bail_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    b = _bail(db, bail_id, user)
    if ech.generer(db, b):
        db.commit()
    bien = db.query(Bien).filter(Bien.id == b.bien_id).first()
    echeances = db.query(Echeance).filter(Echeance.bail_id == b.id).order_by(Echeance.periode).all()
    encaissements = db.query(Encaissement).filter(Encaissement.bail_id == b.id).order_by(Encaissement.id).all()
    s = _soldes(echeances)
    return {
        **BailOut.model_validate(b).model_dump(mode="json"),
        "bien": {"id": bien.id, "reference": bien.reference, "titre": bien.titre, "adresse": bien.adresse,
                 "ville": bien.ville} if bien else None,
        "je_gere": gestionnaire(db, user, b),
        "soldes": {k: _num(v) if isinstance(v, Decimal) else v for k, v in s.items()},
        "echeances": [_echeance_out(e).model_dump(mode="json") for e in echeances],
        "encaissements": [{"id": x.id, "echeance_id": x.echeance_id, "montant": _num(Decimal(x.montant)),
                           "date_paiement": x.date_paiement.isoformat(), "mode": x.mode, "reference": x.reference}
                          for x in encaissements],
    }


class ResiliationIn(BaseModel):
    date_fin: date
    motif: str = Field(..., min_length=3, max_length=300)


@router.post("/baux/{bail_id}/resilier")
def resilier(bail_id: int, data: ResiliationIn, request: Request, user: User = Depends(get_current_active_user),
             db: Session = Depends(get_db)):
    b = _bail(db, bail_id, user, gestion=True)
    if b.statut != "actif":
        raise HTTPException(400, "Ce bail n'est plus actif")
    if data.date_fin < b.date_debut:
        raise HTTPException(400, "La date de fin précède le début du bail")
    # Les échéances déjà émises restent dues (rien n'est effacé) ; seules les suivantes ne seront pas créées.
    derniere = db.query(Echeance).filter(Echeance.bail_id == b.id).order_by(Echeance.periode.desc()).first()
    if derniere and data.date_fin < derniere.fin:
        raise HTTPException(400, f"Une échéance court déjà jusqu'au {derniere.fin:%d/%m/%Y} : "
                                 "la fin du bail ne peut pas la précéder")
    b.statut, b.date_fin, b.motif_resiliation = "resilie", data.date_fin, data.motif
    ech.generer(db, b)
    bien = db.query(Bien).filter(Bien.id == b.bien_id).first()
    if bien and bien.statut == "loue" and data.date_fin <= date.today():
        bien.statut = "disponible"
    db.commit()
    journaliser(db, user, "bail.resilie", "bail", b.id, {"date_fin": data.date_fin.isoformat(), "motif": data.motif}, request)
    if b.locataire_user_id and b.locataire_user_id != user.id:
        notifier(db, b.locataire_user_id, "location", "Fin de bail enregistrée",
                 f"{b.reference} : fin le {data.date_fin:%d/%m/%Y}", action="location", donnees={"bail_id": b.id})
    return detail_bail(b.id, user, db)


# ══ Encaissements ══
class EncaissementIn(BaseModel):
    montant: Montant = Field(..., gt=0)
    date_paiement: date
    mode: str
    reference: Optional[str] = Field(None, max_length=100)
    echeance_id: Optional[int] = None       # vide : imputé aux échéances les plus anciennes

    @model_validator(mode="after")
    def _ok(self):
        if self.mode not in MODES_PAIEMENT:
            raise ValueError(f"mode : {', '.join(MODES_PAIEMENT)}")
        if self.date_paiement > date.today():
            raise ValueError("Un paiement ne peut pas être daté dans le futur")
        return self


@router.post("/baux/{bail_id}/encaissements")
def encaisser(bail_id: int, data: EncaissementIn, request: Request, user: User = Depends(get_current_active_user),
              db: Session = Depends(get_db)):
    """Enregistre un paiement REÇU. Pas d'avance sur des mois non encore émis ; pas de trop-perçu."""
    b = _bail(db, bail_id, user, gestion=True)
    if idempotence.deja_cree(db, request, user.id, "encaissement"):
        # même saisie renvoyée (double clic) : déjà comptée, rien n'est ajouté
        return {"imputations": [], "quittances": [], "deja_enregistre": True, "bail": detail_bail(b.id, user, db)}
    db.query(Bail).filter(Bail.id == b.id).with_for_update().first()    # deux saisies simultanées : l'une attend l'autre
    ech.generer(db, b)
    q = db.query(Echeance).filter(Echeance.bail_id == b.id)
    if data.echeance_id:
        q = q.filter(Echeance.id == data.echeance_id)
    ouvertes = [e for e in q.order_by(Echeance.periode).all() if ech.reste(e) > 0]
    if data.echeance_id and not ouvertes:
        raise HTTPException(400, "Échéance introuvable ou déjà soldée")
    restant = Decimal(data.montant)
    total_ouvert = sum((ech.reste(e) for e in ouvertes), Decimal(0))
    if restant > total_ouvert:
        raise HTTPException(400, f"Montant supérieur au reste dû ({_num(total_ouvert)} {b.devise}) : "
                                 "les avances sur des mois non échus ne sont pas enregistrées")
    lignes, quittances = [], []
    for e in ouvertes:
        if restant <= 0:
            break
        part = min(restant, ech.reste(e))
        e.montant_paye = Decimal(e.montant_paye) + part
        restant -= part
        x = Encaissement(bail_id=b.id, echeance_id=e.id, montant=part, date_paiement=data.date_paiement,
                         mode=data.mode, reference=data.reference, enregistre_par=user.id)
        db.add(x)
        lignes.append((e, part))
        ech.attribuer_quittance(db, e)
        if e.quittance_numero:
            quittances.append(e.quittance_numero)
    if lignes and not idempotence.memoriser(db, request, user.id, "encaissement", lignes[0][0].id):
        db.rollback()
        return {"imputations": [], "quittances": [], "deja_enregistre": True, "bail": detail_bail(b.id, user, db)}
    db.commit()
    journaliser(db, user, "bail.encaissement", "bail", b.id,
                {"montant": str(data.montant), "mode": data.mode,
                 "echeances": [e.periode.isoformat() for e, _ in lignes]}, request)
    if b.locataire_user_id and b.locataire_user_id != user.id:
        notifier(db, b.locataire_user_id, "location", "Paiement de loyer enregistré",
                 f"{_num(Decimal(data.montant))} {b.devise} reçus le {data.date_paiement:%d/%m/%Y}"
                 + (f" — quittance {', '.join(quittances)}" if quittances else ""),
                 action="location", donnees={"bail_id": b.id})
    return {"imputations": [{"echeance_id": e.id, "periode": e.periode.isoformat(), "montant": _num(p)} for e, p in lignes],
            "quittances": quittances, "bail": detail_bail(b.id, user, db)}


# ══ Quittance ══
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")


SYMBOLES = {"XOF": "FCFA", "XAF": "FCFA"}


def _montant_txt(v, devise):
    devise = SYMBOLES.get(devise, devise)
    v = Decimal(v)
    entier = f"{int(v):,}".replace(",", " ")
    return (entier if v == v.to_integral_value() else f"{entier},{str(v.quantize(Decimal('0.01')))[-2:]}") + f" {devise}"


@router.get("/echeances/{echeance_id}/quittance", response_class=HTMLResponse)
def quittance(echeance_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Quittance de loyer imprimable (HTML), délivrée seulement pour une échéance intégralement payée."""
    e = db.query(Echeance).filter(Echeance.id == echeance_id).first()
    if not e:
        raise HTTPException(404, "Échéance introuvable")
    b = _bail(db, e.bail_id, user)
    if not e.quittance_numero:
        raise HTTPException(400, "Quittance disponible une fois l'échéance intégralement payée")
    bien = db.query(Bien).filter(Bien.id == b.bien_id).first()
    paiements = db.query(Encaissement).filter(Encaissement.echeance_id == e.id).order_by(Encaissement.date_paiement).all()
    h = html.escape
    adresse = ", ".join(x for x in (bien.adresse, bien.quartier, bien.commune, bien.ville) if x) if bien else ""
    gestionnaire_nom = _org_nom(db, b)
    mandat = f" (représenté par son mandataire {gestionnaire_nom})" if gestionnaire_nom and gestionnaire_nom != b.bailleur_nom else ""
    periode = f"{MOIS[e.periode.month - 1]} {e.periode.year}"
    lignes_paiement = "".join(
        f"<li>{p.date_paiement:%d/%m/%Y} — {h(_montant_txt(p.montant, b.devise))} ({h(p.mode.replace('_', ' '))}"
        f"{', réf. ' + h(p.reference) if p.reference else ''})</li>" for p in paiements)
    page = f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>Quittance {h(e.quittance_numero)}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{{font-family:Georgia,serif;max-width:720px;margin:32px auto;padding:0 20px;color:#1b2a22;line-height:1.5}}
h1{{font-size:22px;margin:0}} .num{{color:#6b7a70}} table{{width:100%;border-collapse:collapse;margin:16px 0}}
td{{padding:6px 0;border-bottom:1px solid #e3e0d4}} td:last-child{{text-align:right}} .total td{{font-weight:bold}}
.note{{font-size:12px;color:#6b7a70;margin-top:28px}} @media print{{button{{display:none}}}}
</style></head><body>
<button onclick="window.print()">Imprimer / enregistrer en PDF</button>
<h1>Quittance de loyer — {h(periode)}</h1>
<p class="num">N° {h(e.quittance_numero)} · Bail {h(b.reference or '')}</p>
<p>Je soussigné(e) <strong>{h(b.bailleur_nom)}</strong>, bailleur{h(mandat)},
déclare avoir reçu de <strong>{h(b.locataire_nom)}</strong> la somme de
<strong>{h(_montant_txt(ech.du(e), b.devise))}</strong> au titre du loyer et des charges du logement situé :
{h((bien.titre if bien else '') + (' — ' + adresse if adresse else ''))},
pour la période du {e.debut:%d/%m/%Y} au {e.fin:%d/%m/%Y}.</p>
<table>
<tr><td>Loyer</td><td>{h(_montant_txt(e.loyer, b.devise))}</td></tr>
<tr><td>Charges</td><td>{h(_montant_txt(e.charges, b.devise))}</td></tr>
<tr class="total"><td>Total reçu</td><td>{h(_montant_txt(ech.du(e), b.devise))}</td></tr>
</table>
<p>Paiement(s) :</p><ul>{lignes_paiement}</ul>
<p>Quittance établie le {e.quittance_le.astimezone(timezone.utc):%d/%m/%Y}, pour servir et valoir ce que de droit.
Elle annule tout reçu partiel délivré pour cette période.</p>
<p class="note">Document établi par REZI à partir des paiements enregistrés par le bailleur ou son mandataire.
La présente quittance ne libère le locataire que pour la période indiquée.</p>
</body></html>"""
    return HTMLResponse(page, headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'"})


def _org_nom(db, b: Bail) -> str:
    if not b.organisation_id:
        return ""
    o = db.query(Organisation).filter(Organisation.id == b.organisation_id).first()
    return o.nom if o else ""


# ══ Tableau de bord ══
@router.get("/tableau-de-bord")
def tableau_de_bord(organisation_id: Optional[int] = None, user: User = Depends(get_current_active_user),
                    db: Session = Depends(get_db)):
    """Loyers du mois : attendus, encaissés, impayés cumulés, taux de recouvrement (baux que je gère)."""
    baux = [b for b in db.query(Bail).filter(Bail.organisation_id == organisation_id).all()] if organisation_id else None
    if organisation_id:
        exiger(db, user, organisation_id, roles=GESTION + ("lecteur",))
    else:
        baux = [b for b in db.query(Bail).all() if gestionnaire(db, user, b)] if user.role == "admin" else \
            [b for b in db.query(Bail).filter(or_(Bail.bailleur_user_id == user.id, Bail.cree_par == user.id)).all()]
    for b in baux:
        ech.generer(db, b)
    db.commit()
    ids = [b.id for b in baux]
    echeances = db.query(Echeance).filter(Echeance.bail_id.in_(ids)).all() if ids else []
    mois = date.today().replace(day=1)
    du_mois = [e for e in echeances if e.periode == mois]
    attendu = sum((ech.du(e) for e in du_mois), Decimal(0))
    encaisse = sum((Decimal(e.montant_paye) for e in du_mois), Decimal(0))
    s = _soldes(echeances)
    devises = sorted({b.devise for b in baux})
    return {
        "baux_actifs": sum(1 for b in baux if b.statut == "actif"),
        "mois": mois.isoformat(),
        "devises": devises,
        "attendu_mois": _num(attendu), "encaisse_mois": _num(encaisse),
        "taux_recouvrement_mois": round(float(encaisse / attendu) * 100, 1) if attendu else None,
        "impaye_total": _num(s["impaye"]), "echeances_en_retard": s["echeances_en_retard"],
        "avertissement": "Montants additionnés tels quels : vérifiez qu'ils sont dans une seule devise." if len(devises) > 1 else None,
    }


# ══ Demandes d'intervention du locataire (fuite, panne, serrure…) ══
class DemandeInterventionIn(BaseModel):
    titre: str = Field(..., min_length=3, max_length=200)
    description: Optional[str] = Field(None, max_length=5000)
    priorite: str = "normale"


@router.post("/baux/{bail_id}/interventions")
def signaler_probleme(bail_id: int, data: DemandeInterventionIn, request: Request,
                      user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Le locataire (ou le gestionnaire) signale un problème dans le logement : le gestionnaire est prévenu et
    suit la demande comme toute intervention (Patrimoine si le bien est dans un bâtiment)."""
    from modules.patrimoine.models import Intervention, PRIORITES
    from services.audit import journaliser
    from services.notifications import notifier
    b = _bail(db, bail_id, user)
    if b.statut != "actif":
        raise HTTPException(400, "Ce bail n'est plus actif")
    if data.priorite not in PRIORITES:
        raise HTTPException(400, f"priorite : {', '.join(PRIORITES)}")
    bien = db.query(Bien).filter(Bien.id == b.bien_id).first()
    i = Intervention(batiment_id=bien.batiment_id if bien else None, lot_id=bien.lot_id if bien else None,
                     bien_id=b.bien_id, bail_id=b.id, demandeur_id=user.id, statut="ouverte",
                     titre=data.titre, description=data.description, priorite=data.priorite)
    db.add(i)
    db.commit()
    db.refresh(i)
    journaliser(db, user, "intervention.ouverte", "bail", b.id, {"intervention_id": i.id, "priorite": i.priorite}, request)
    # prévenir le bailleur et les gestionnaires de l'agence
    dest = {u for u in (b.bailleur_user_id, b.cree_par) if u}
    if b.organisation_id:
        from modules.organisations.models import MembreOrganisation
        dest |= {m.user_id for m in db.query(MembreOrganisation).filter(
            MembreOrganisation.organisation_id == b.organisation_id, MembreOrganisation.actif.is_(True),
            MembreOrganisation.role.in_(GESTION)).all()}
    for uid in dest - {user.id}:
        notifier(db, uid, "intervention", f"Problème signalé ({i.priorite})",
                 f"{bien.titre if bien else 'Logement'} — {i.titre}", action="locations",
                 donnees={"intervention_id": i.id, "bail_id": b.id})
    return _intervention_out(i)


@router.get("/baux/{bail_id}/interventions")
def interventions_du_bail(bail_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    from modules.patrimoine.models import Intervention
    b = _bail(db, bail_id, user)
    return [_intervention_out(i) for i in db.query(Intervention).filter(Intervention.bail_id == b.id)
            .order_by(Intervention.id.desc()).limit(200).all()]


def _intervention_out(i):
    return {"id": i.id, "titre": i.titre, "description": i.description, "priorite": i.priorite, "statut": i.statut,
            "prestataire": i.prestataire, "date_prevue": i.date_prevue.isoformat() if i.date_prevue else None,
            "date_realisation": i.date_realisation.isoformat() if i.date_realisation else None, "rapport": i.rapport,
            "created_at": i.created_at.isoformat() if i.created_at else None}
