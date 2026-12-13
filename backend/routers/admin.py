"""
Administration (réservé aux comptes admin) : comptes, annonces, réservations, paiements,
avis, statistiques et journal d'audit. Chaque modification est tracée dans le journal.
"""
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models.audit import JournalAudit
from models.paiement import Paiement
from models.reservation import Reservation, Avis
from models.residence import Residence
from models.user import User, DemandeProprietaire
from routers.auth import get_admin_user, user_to_dict
from services.audit import journaliser

router = APIRouter()

ROLES = ("usager", "proprietaire", "admin")


@router.post("/test-email")
async def tester_email(admin: User = Depends(get_admin_user)):
    """Envoie un e-mail de test à l'administrateur connecté : vérifie la configuration (Resend ou SMTP)."""
    from services.email_service import envoyer_email, moyen_email
    moyen = moyen_email()
    if moyen == "aucun":
        raise HTTPException(503, "Aucun envoi d'e-mail configuré : renseignez SMTP_HOST, SMTP_USER et SMTP_PASSWORD "
                                 "(ou RESEND_API_KEY et RESEND_FROM) dans .env, puis redémarrez le backend.")
    ok = await envoyer_email(admin.email, "REZI — e-mail de test",
                             "<p>La configuration des e-mails de REZI fonctionne : les codes d'inscription partiront.</p>")
    if not ok:
        raise HTTPException(502, f"Échec de l'envoi par {moyen.upper()} : voir « docker compose logs backend | grep -i email ».")
    return {"message": f"E-mail de test envoyé à {admin.email} (par {moyen.upper()})", "moyen": moyen}


@router.get("/stats")
def statistiques(admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    """Indicateurs calculés sur les données réelles."""
    par_role = dict(db.query(User.role, func.count()).group_by(User.role).all())
    par_statut = dict(db.query(Reservation.statut, func.count()).group_by(Reservation.statut).all())
    encaisse = db.query(func.coalesce(func.sum(Paiement.montant_total), 0))\
        .filter(Paiement.statut == "confirme", Paiement.simule.isnot(True)).scalar()
    return {
        "utilisateurs": {"total": sum(par_role.values()), "par_role": par_role,
                         "actifs": db.query(User).filter(User.is_active.is_(True)).count()},
        "residences": {"publiees": db.query(Residence).filter(Residence.archived_at.is_(None)).count(),
                       "archivees": db.query(Residence).filter(Residence.archived_at.isnot(None)).count()},
        "reservations": {"total": sum(par_statut.values()), "par_statut": par_statut},
        "paiements": {"confirmes": db.query(Paiement).filter(Paiement.statut == "confirme", Paiement.simule.isnot(True)).count(),
                      "montant_encaisse_xof": Decimal(encaisse or 0)},
        "avis": {"publies": db.query(Avis).filter(Avis.publie.is_(True)).count(),
                 "masques": db.query(Avis).filter(Avis.publie.is_(False)).count()},
        "demandes_proprietaire_en_attente": db.query(DemandeProprietaire).filter(DemandeProprietaire.statut == "en_attente").count(),
    }


class ModifUtilisateur(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None
    documents_verified: Optional[bool] = None


@router.patch("/utilisateurs/{user_id}")
def modifier_utilisateur(user_id: int, data: ModifUtilisateur, request: Request,
                         admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    u = db.query(User).filter(User.id == user_id).with_for_update().first()
    if not u:
        raise HTTPException(404, "Utilisateur introuvable")
    if u.id == admin.id and (data.role not in (None, "admin") or data.is_active is False):
        raise HTTPException(400, "Vous ne pouvez pas retirer vos propres droits ni désactiver votre compte")
    avant = {"role": u.role, "is_active": u.is_active, "documents_verified": u.documents_verified}
    if data.role is not None:
        if data.role not in ROLES:
            raise HTTPException(400, f"Rôle inconnu (valeurs : {', '.join(ROLES)})")
        u.role = data.role
    if data.is_active is not None:
        u.is_active = data.is_active
    if data.documents_verified is not None:
        u.documents_verified = data.documents_verified
    if (data.role is not None and data.role != avant["role"]) or data.is_active is False:
        u.token_version = (u.token_version or 0) + 1   # sessions fermées : nouveaux droits appliqués
    db.commit()
    apres = {"role": u.role, "is_active": u.is_active, "documents_verified": u.documents_verified}
    journaliser(db, admin, "utilisateur.modifie", "user", u.id, {"avant": avant, "apres": apres}, request)
    return {**user_to_dict(u), "is_verified": bool(u.is_verified)}


@router.get("/reservations")
def reservations(statut: Optional[str] = None, limit: int = 200, offset: int = 0,
                 admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    from routers.reservations import resa_to_dict
    q = db.query(Reservation)
    if statut:
        q = q.filter(Reservation.statut == statut)
    return [resa_to_dict(r) for r in q.order_by(Reservation.id.desc()).offset(offset).limit(min(limit, 500)).all()]


@router.get("/paiements")
def paiements(statut: Optional[str] = None, limit: int = 200, offset: int = 0,
              admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    from routers.paiements import _paiement_dict
    q = db.query(Paiement)
    if statut:
        q = q.filter(Paiement.statut == statut)
    return [{**_paiement_dict(p), "usager_id": p.usager_id, "numero_telephone": p.numero_telephone,
             "created_at": p.created_at} for p in q.order_by(Paiement.id.desc()).offset(offset).limit(min(limit, 500)).all()]


class ModerationAvis(BaseModel):
    publie: bool
    motif: Optional[str] = None


@router.patch("/avis/{avis_id}")
def moderer_avis(avis_id: int, data: ModerationAvis, request: Request,
                 admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    from routers.reservations import _recalculer_note
    a = db.query(Avis).filter(Avis.id == avis_id).first()
    if not a:
        raise HTTPException(404, "Avis introuvable")
    a.publie = data.publie
    db.flush()
    _recalculer_note(db, a.residence_id)
    db.commit()
    journaliser(db, admin, "avis.publie" if data.publie else "avis.masque", "avis", a.id, {"motif": data.motif}, request)
    return {"id": a.id, "publie": a.publie}


@router.get("/journal")
def journal(action: Optional[str] = None, acteur_id: Optional[int] = None, objet_type: Optional[str] = None,
            objet_id: Optional[int] = None, limit: int = 100, offset: int = 0,
            admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    q = db.query(JournalAudit)
    if action:
        q = q.filter(JournalAudit.action.like(f"{action}%"))
    if acteur_id:
        q = q.filter(JournalAudit.acteur_id == acteur_id)
    if objet_type:
        q = q.filter(JournalAudit.objet_type == objet_type)
    if objet_id:
        q = q.filter(JournalAudit.objet_id == objet_id)
    return [{"id": j.id, "acteur_id": j.acteur_id, "action": j.action, "objet_type": j.objet_type,
             "objet_id": j.objet_id, "details": j.details, "ip": j.ip, "date": j.created_at}
            for j in q.order_by(JournalAudit.id.desc()).offset(offset).limit(min(limit, 500)).all()]
