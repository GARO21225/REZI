"""Contrôle d'accès par organisation."""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from modules.organisations.models import MembreOrganisation, Organisation

# Rôles autorisés à gérer (créer / modifier) les données de l'organisation
GESTION = ("responsable", "administrateur", "agent")
ADMINISTRATION = ("responsable", "administrateur")


def role_dans(db: Session, user, organisation_id: int):
    """Rôle actif de `user` dans l'organisation, « plateforme » pour un admin REZI, sinon None."""
    if user is None:
        return None
    if getattr(user, "role", None) == "admin":
        return "plateforme"
    m = db.query(MembreOrganisation).filter(
        MembreOrganisation.organisation_id == organisation_id,
        MembreOrganisation.user_id == user.id,
        MembreOrganisation.actif.is_(True),
    ).first()
    return m.role if m else None


def exiger(db: Session, user, organisation_id: int, roles=GESTION) -> Organisation:
    org = db.query(Organisation).filter(Organisation.id == organisation_id).first()
    if not org or not org.actif:
        raise HTTPException(404, "Organisation introuvable")
    role = role_dans(db, user, organisation_id)
    if role != "plateforme" and role not in roles:
        raise HTTPException(403, "Accès réservé aux membres habilités de cette organisation")
    return org


def organisations_de(db: Session, user) -> list:
    return [m.organisation_id for m in db.query(MembreOrganisation).filter(
        MembreOrganisation.user_id == user.id, MembreOrganisation.actif.is_(True)).all()]
