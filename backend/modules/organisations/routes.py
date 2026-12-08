from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from modules.organisations.acces import exiger, ADMINISTRATION, GESTION, role_dans
from modules.organisations.models import Organisation, MembreOrganisation, TYPES_ORGANISATION, ROLES_MEMBRE
from routers.auth import get_current_active_user
from services.audit import journaliser

router = APIRouter()


class OrganisationIn(BaseModel):
    nom: str = Field(..., min_length=2, max_length=200)
    type: str = "agence"
    rccm: Optional[str] = Field(None, max_length=60)
    email: Optional[EmailStr] = None
    telephone: Optional[str] = Field(None, max_length=40)
    adresse: Optional[str] = Field(None, max_length=300)
    ville: Optional[str] = Field(None, max_length=100)


class OrganisationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nom: str
    type: str
    rccm: Optional[str] = None
    email: Optional[str] = None
    telephone: Optional[str] = None
    adresse: Optional[str] = None
    ville: Optional[str] = None
    logo_url: Optional[str] = None
    actif: bool
    mon_role: Optional[str] = None


class MembreIn(BaseModel):
    email: EmailStr
    role: str = "agent"


class MembreOut(BaseModel):
    id: int
    user_id: int
    nom: str
    email: str
    role: str
    actif: bool


def _out(org: Organisation, role=None) -> OrganisationOut:
    o = OrganisationOut.model_validate(org)
    o.mon_role = role
    return o


@router.post("/", response_model=OrganisationOut)
def creer(data: OrganisationIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    if data.type not in TYPES_ORGANISATION:
        raise HTTPException(400, f"Type inconnu ({', '.join(TYPES_ORGANISATION)})")
    org = Organisation(**data.model_dump(), created_by=user.id)
    db.add(org)
    db.flush()
    db.add(MembreOrganisation(organisation_id=org.id, user_id=user.id, role="responsable"))
    db.commit()
    journaliser(db, user, "organisation.creee", "organisation", org.id, {"nom": org.nom}, request)
    return _out(org, "responsable")


@router.get("/", response_model=List[OrganisationOut])
def mes_organisations(user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    membres = db.query(MembreOrganisation).filter(MembreOrganisation.user_id == user.id, MembreOrganisation.actif.is_(True)).all()
    return [_out(m.organisation, m.role) for m in membres if m.organisation.actif]


@router.get("/{org_id}", response_model=OrganisationOut)
def detail(org_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    org = exiger(db, user, org_id, roles=ROLES_MEMBRE)
    return _out(org, role_dans(db, user, org_id))


@router.put("/{org_id}", response_model=OrganisationOut)
def modifier(org_id: int, data: OrganisationIn, request: Request, user: User = Depends(get_current_active_user),
             db: Session = Depends(get_db)):
    org = exiger(db, user, org_id, roles=ADMINISTRATION)
    if data.type not in TYPES_ORGANISATION:
        raise HTTPException(400, "Type inconnu")
    for k, v in data.model_dump().items():
        setattr(org, k, v)
    db.commit()
    journaliser(db, user, "organisation.modifiee", "organisation", org.id, None, request)
    return _out(org, role_dans(db, user, org_id))


@router.get("/{org_id}/membres", response_model=List[MembreOut])
def membres(org_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    exiger(db, user, org_id, roles=ROLES_MEMBRE)
    rows = db.query(MembreOrganisation).filter(MembreOrganisation.organisation_id == org_id).all()
    return [MembreOut(id=m.id, user_id=m.user_id, nom=f"{m.user.prenom} {m.user.nom}", email=m.user.email,
                      role=m.role, actif=m.actif) for m in rows]


@router.post("/{org_id}/membres", response_model=MembreOut)
def ajouter_membre(org_id: int, data: MembreIn, request: Request, user: User = Depends(get_current_active_user),
                   db: Session = Depends(get_db)):
    """Ajoute un compte REZI existant (par son email) à l'organisation."""
    exiger(db, user, org_id, roles=ADMINISTRATION)
    if data.role not in ROLES_MEMBRE:
        raise HTTPException(400, f"Rôle inconnu ({', '.join(ROLES_MEMBRE)})")
    cible = db.query(User).filter(User.email == data.email.lower(), User.is_active.is_(True)).first()
    if not cible:
        raise HTTPException(404, "Aucun compte REZI actif avec cet email : la personne doit d'abord s'inscrire")
    m = db.query(MembreOrganisation).filter(MembreOrganisation.organisation_id == org_id,
                                            MembreOrganisation.user_id == cible.id).first()
    if m:
        m.role, m.actif = data.role, True
    else:
        m = MembreOrganisation(organisation_id=org_id, user_id=cible.id, role=data.role)
        db.add(m)
    db.commit()
    journaliser(db, user, "organisation.membre_ajoute", "organisation", org_id, {"user_id": cible.id, "role": data.role}, request)
    return MembreOut(id=m.id, user_id=cible.id, nom=f"{cible.prenom} {cible.nom}", email=cible.email, role=m.role, actif=m.actif)


@router.delete("/{org_id}/membres/{membre_id}")
def retirer_membre(org_id: int, membre_id: int, request: Request, user: User = Depends(get_current_active_user),
                   db: Session = Depends(get_db)):
    exiger(db, user, org_id, roles=ADMINISTRATION)
    m = db.query(MembreOrganisation).filter(MembreOrganisation.id == membre_id, MembreOrganisation.organisation_id == org_id).first()
    if not m:
        raise HTTPException(404, "Membre introuvable")
    if m.role == "responsable" and db.query(MembreOrganisation).filter(
            MembreOrganisation.organisation_id == org_id, MembreOrganisation.role == "responsable",
            MembreOrganisation.actif.is_(True)).count() <= 1:
        raise HTTPException(400, "L'organisation doit garder au moins un responsable")
    m.actif = False   # désactivé, jamais effacé (historique des dossiers)
    db.commit()
    journaliser(db, user, "organisation.membre_retire", "organisation", org_id, {"user_id": m.user_id}, request)
    return {"message": "Membre retiré"}


__all__ = ["router", "GESTION"]
