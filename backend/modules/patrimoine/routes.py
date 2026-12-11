"""
API du jumeau numérique : /api/patrimoine

Équipements d'un bâtiment (par niveau / lot), demandes d'intervention et leur suivi,
vue « jumeau » complète d'un bâtiment (structure, modèle 3D, équipements, interventions).
Droits : ceux du bâtiment (organisation propriétaire ou créateur) ; un occupant (propriétaire
d'un bien situé dans le bâtiment) peut signaler un problème.
"""
from datetime import date, datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from modules.biens.models import Batiment, Niveau, Lot, Bien
from modules.biens.routes import batiment_dict, _batiment_modifiable
from modules.commun import Montant
from modules.organisations.acces import role_dans
from modules.patrimoine.models import (Equipement, Intervention, CATEGORIES_EQUIPEMENT, ETATS_EQUIPEMENT,
                                       PRIORITES, STATUTS_INTERVENTION)
from routers.auth import get_current_active_user
from services.audit import journaliser
from services.notifications import notifier

router = APIRouter()


def _batiment(db: Session, batiment_id: int) -> Batiment:
    b = db.query(Batiment).filter(Batiment.id == batiment_id).first()
    if not b:
        raise HTTPException(404, "Bâtiment introuvable")
    return b


def _gestionnaire(db: Session, user, bat: Batiment) -> bool:
    if user.role == "admin" or bat.cree_par == user.id:
        return True
    return bool(bat.organisation_id) and role_dans(db, user, bat.organisation_id) in ("responsable", "administrateur", "agent")


def _occupant(db: Session, user, bat: Batiment) -> bool:
    return db.query(Bien).filter(Bien.batiment_id == bat.id, Bien.proprietaire_user_id == user.id).first() is not None


def _lecture(db: Session, user, batiment_id: int) -> Batiment:
    bat = _batiment(db, batiment_id)
    lecture_org = bat.organisation_id and role_dans(db, user, bat.organisation_id)
    if not (_gestionnaire(db, user, bat) or lecture_org or _occupant(db, user, bat)):
        raise HTTPException(404, "Bâtiment introuvable")
    return bat


# ══ Équipements ══
class EquipementIn(BaseModel):
    categorie: str
    nom: str = Field(..., min_length=2, max_length=200)
    niveau_id: Optional[int] = None
    lot_id: Optional[int] = None
    marque: Optional[str] = Field(None, max_length=100)
    modele: Optional[str] = Field(None, max_length=100)
    numero_serie: Optional[str] = Field(None, max_length=100)
    date_installation: Optional[date] = None
    garantie_jusqu_au: Optional[date] = None
    etat: str = "bon"
    position_3d: Optional[dict] = None
    notes: Optional[str] = Field(None, max_length=5000)

    @field_validator("categorie")
    @classmethod
    def _c(cls, v):
        if v not in CATEGORIES_EQUIPEMENT:
            raise ValueError(f"categorie : {', '.join(CATEGORIES_EQUIPEMENT)}")
        return v

    @field_validator("etat")
    @classmethod
    def _e(cls, v):
        if v not in ETATS_EQUIPEMENT:
            raise ValueError(f"etat : {', '.join(ETATS_EQUIPEMENT)}")
        return v

    @field_validator("position_3d")
    @classmethod
    def _p(cls, v):
        if v is not None and (set(v) - {"x", "y", "z"} or not all(isinstance(v.get(k, 0), (int, float)) for k in "xyz")):
            raise ValueError("position_3d : {x, y, z} numériques")
        return v


class EquipementOut(EquipementIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    batiment_id: int
    garantie_active: Optional[bool] = None


def _eq_out(e: Equipement) -> EquipementOut:
    o = EquipementOut.model_validate(e)
    o.garantie_active = (e.garantie_jusqu_au >= date.today()) if e.garantie_jusqu_au else None
    return o


def _verifier_emplacement(db, bat_id, niveau_id, lot_id):
    if niveau_id and not db.query(Niveau).filter(Niveau.id == niveau_id, Niveau.batiment_id == bat_id).first():
        raise HTTPException(400, "Ce niveau n'appartient pas au bâtiment")
    if lot_id and not db.query(Lot).filter(Lot.id == lot_id, Lot.batiment_id == bat_id).first():
        raise HTTPException(400, "Ce lot n'appartient pas au bâtiment")


@router.post("/batiments/{batiment_id}/equipements", response_model=EquipementOut)
def ajouter_equipement(batiment_id: int, data: EquipementIn, request: Request, user: User = Depends(get_current_active_user),
                       db: Session = Depends(get_db)):
    bat = _batiment_modifiable(db, user, batiment_id)
    _verifier_emplacement(db, bat.id, data.niveau_id, data.lot_id)
    e = Equipement(batiment_id=bat.id, **data.model_dump())
    db.add(e)
    db.commit()
    db.refresh(e)
    journaliser(db, user, "equipement.ajoute", "batiment", bat.id, {"equipement_id": e.id, "nom": e.nom}, request)
    return _eq_out(e)


@router.get("/batiments/{batiment_id}/equipements", response_model=List[EquipementOut])
def equipements(batiment_id: int, etat: Optional[str] = None, categorie: Optional[str] = None,
                user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    bat = _lecture(db, user, batiment_id)
    q = db.query(Equipement).filter(Equipement.batiment_id == bat.id)
    if etat:
        q = q.filter(Equipement.etat == etat)
    if categorie:
        q = q.filter(Equipement.categorie == categorie)
    return [_eq_out(e) for e in q.order_by(Equipement.id).all()]


@router.put("/equipements/{equipement_id}", response_model=EquipementOut)
def modifier_equipement(equipement_id: int, data: EquipementIn, user: User = Depends(get_current_active_user),
                        db: Session = Depends(get_db)):
    e = db.query(Equipement).filter(Equipement.id == equipement_id).first()
    if not e:
        raise HTTPException(404, "Équipement introuvable")
    _batiment_modifiable(db, user, e.batiment_id)
    _verifier_emplacement(db, e.batiment_id, data.niveau_id, data.lot_id)
    for k, v in data.model_dump().items():
        setattr(e, k, v)
    db.commit()
    db.refresh(e)
    return _eq_out(e)


# ══ Interventions ══
class InterventionIn(BaseModel):
    titre: str = Field(..., min_length=3, max_length=200)
    description: Optional[str] = Field(None, max_length=10000)
    priorite: str = "normale"
    lot_id: Optional[int] = None
    equipement_id: Optional[int] = None

    @field_validator("priorite")
    @classmethod
    def _p(cls, v):
        if v not in PRIORITES:
            raise ValueError(f"priorite : {', '.join(PRIORITES)}")
        return v


class InterventionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    batiment_id: Optional[int] = None
    bien_id: Optional[int] = None
    bail_id: Optional[int] = None
    lot_id: Optional[int] = None
    equipement_id: Optional[int] = None
    titre: str
    description: Optional[str] = None
    priorite: str
    statut: str
    demandeur_id: Optional[int] = None
    assigne_a: Optional[int] = None
    prestataire: Optional[str] = None
    date_prevue: Optional[datetime] = None
    date_realisation: Optional[datetime] = None
    cout: Optional[Montant] = None
    devise: str
    rapport: Optional[str] = None
    etat_equipement_apres: Optional[str] = None
    created_at: Optional[datetime] = None


@router.post("/batiments/{batiment_id}/interventions", response_model=InterventionOut)
def signaler(batiment_id: int, data: InterventionIn, request: Request, user: User = Depends(get_current_active_user),
             db: Session = Depends(get_db)):
    """Demande d'intervention : par le gestionnaire du bâtiment ou un occupant."""
    bat = _batiment(db, batiment_id)
    if not (_gestionnaire(db, user, bat) or _occupant(db, user, bat)):
        raise HTTPException(404, "Bâtiment introuvable")
    _verifier_emplacement(db, bat.id, None, data.lot_id)
    if data.equipement_id and not db.query(Equipement).filter(Equipement.id == data.equipement_id, Equipement.batiment_id == bat.id).first():
        raise HTTPException(400, "Cet équipement n'appartient pas au bâtiment")
    i = Intervention(batiment_id=bat.id, demandeur_id=user.id, statut="ouverte", **data.model_dump())
    db.add(i)
    if data.equipement_id and data.priorite == "urgente":
        db.query(Equipement).filter(Equipement.id == data.equipement_id).update({"etat": "defaillant"})
    db.commit()
    db.refresh(i)
    journaliser(db, user, "intervention.ouverte", "batiment", bat.id, {"intervention_id": i.id, "priorite": i.priorite}, request)
    if bat.organisation_id:
        from modules.organisations.models import MembreOrganisation
        for m in db.query(MembreOrganisation).filter(MembreOrganisation.organisation_id == bat.organisation_id,
                                                     MembreOrganisation.actif.is_(True),
                                                     MembreOrganisation.role.in_(("responsable", "administrateur"))).all():
            if m.user_id != user.id:
                notifier(db, m.user_id, "intervention", f"Intervention {i.priorite}", f"{bat.nom} — {i.titre}",
                         action="patrimoine", donnees={"intervention_id": i.id, "batiment_id": bat.id})
    return i


class SuiviIn(BaseModel):
    statut: str
    assigne_a: Optional[int] = None
    prestataire: Optional[str] = Field(None, max_length=200)
    date_prevue: Optional[datetime] = None
    cout: Optional[Montant] = Field(None, ge=0)
    rapport: Optional[str] = Field(None, max_length=10000)
    etat_equipement_apres: Optional[str] = None


@router.post("/interventions/{intervention_id}/suivi", response_model=InterventionOut)
def suivre(intervention_id: int, data: SuiviIn, request: Request, user: User = Depends(get_current_active_user),
           db: Session = Depends(get_db)):
    i = db.query(Intervention).filter(Intervention.id == intervention_id).with_for_update().first()
    if not i:
        raise HTTPException(404, "Intervention introuvable")
    bat = _batiment(db, i.batiment_id) if i.batiment_id else None
    if bat is not None:
        autorise = _gestionnaire(db, user, bat)
    else:   # demande d'un locataire sur un bien sans bâtiment : le gestionnaire du bail
        from modules.location.models import Bail
        from modules.location.routes import gestionnaire as gestionnaire_bail
        bail = db.query(Bail).filter(Bail.id == i.bail_id).first() if i.bail_id else None
        autorise = bool(bail and gestionnaire_bail(db, user, bail))
    if not (autorise or (i.assigne_a == user.id)):
        raise HTTPException(403, "Réservé au gestionnaire du bâtiment et à la personne assignée")
    if data.statut not in STATUTS_INTERVENTION:
        raise HTTPException(400, f"statut : {', '.join(STATUTS_INTERVENTION)}")
    if i.statut in ("terminee", "annulee"):
        raise HTTPException(400, f"Intervention déjà {i.statut}")
    if data.etat_equipement_apres and data.etat_equipement_apres not in ETATS_EQUIPEMENT:
        raise HTTPException(400, f"etat_equipement_apres : {', '.join(ETATS_EQUIPEMENT)}")
    if data.statut == "terminee" and not data.rapport:
        raise HTTPException(400, "Un rapport d'intervention est requis pour clore")
    for k in ("assigne_a", "prestataire", "date_prevue", "cout", "rapport", "etat_equipement_apres"):
        if getattr(data, k) is not None:
            setattr(i, k, getattr(data, k))
    i.statut = data.statut
    if data.statut == "terminee":
        i.date_realisation = datetime.now(timezone.utc)
        if i.equipement_id and data.etat_equipement_apres:
            db.query(Equipement).filter(Equipement.id == i.equipement_id).update({"etat": data.etat_equipement_apres})
    db.commit()
    db.refresh(i)
    journaliser(db, user, f"intervention.{i.statut}", "batiment" if bat else "bail", bat.id if bat else i.bail_id,
                {"intervention_id": i.id}, request)
    if i.demandeur_id and i.demandeur_id != user.id:
        notifier(db, i.demandeur_id, "intervention", f"Intervention {i.statut.replace('_', ' ')}", i.titre,
                 action="patrimoine", donnees={"intervention_id": i.id})
    return i


@router.get("/batiments/{batiment_id}/interventions", response_model=List[InterventionOut])
def interventions(batiment_id: int, statut: Optional[str] = None, equipement_id: Optional[int] = None,
                  user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    bat = _lecture(db, user, batiment_id)
    q = db.query(Intervention).filter(Intervention.batiment_id == bat.id)
    if not _gestionnaire(db, user, bat) and not (bat.organisation_id and role_dans(db, user, bat.organisation_id)):
        q = q.filter(Intervention.demandeur_id == user.id)       # un occupant voit ses propres demandes
    if statut:
        q = q.filter(Intervention.statut == statut)
    if equipement_id:
        q = q.filter(Intervention.equipement_id == equipement_id)
    return q.order_by(Intervention.id.desc()).all()


# ══ Vue jumeau numérique ══
@router.get("/batiments/{batiment_id}/jumeau")
def jumeau(batiment_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Le bâtiment tel qu'il est : structure, modèle 3D, équipements par niveau / lot, interventions,
    indicateurs (équipements à surveiller, coûts de maintenance)."""
    bat = _lecture(db, user, batiment_id)
    if not (_gestionnaire(db, user, bat) or (bat.organisation_id and role_dans(db, user, bat.organisation_id))):
        raise HTTPException(403, "Vue complète réservée au gestionnaire du bâtiment")
    struct = batiment_dict(db, bat)
    eqs = db.query(Equipement).filter(Equipement.batiment_id == bat.id).all()
    ouvertes = db.query(Intervention).filter(Intervention.batiment_id == bat.id,
                                             Intervention.statut.in_(("ouverte", "planifiee", "en_cours"))).all()
    cout_annee = db.query(func.coalesce(func.sum(Intervention.cout), 0)).filter(
        Intervention.batiment_id == bat.id, Intervention.statut == "terminee",
        Intervention.date_realisation >= datetime(date.today().year, 1, 1, tzinfo=timezone.utc)).scalar()
    par_lieu = {}
    for e in eqs:
        cle = f"lot:{e.lot_id}" if e.lot_id else (f"niveau:{e.niveau_id}" if e.niveau_id else "batiment")
        par_lieu.setdefault(cle, []).append(_eq_out(e).model_dump(mode="json"))
    biens = db.query(Bien).filter(Bien.batiment_id == bat.id, Bien.archived_at.is_(None)).all()
    return {
        **struct,
        "equipements_par_emplacement": par_lieu,
        "interventions_en_cours": [InterventionOut.model_validate(i).model_dump(mode="json") for i in ouvertes],
        "biens": [{"id": b.id, "reference": b.reference, "titre": b.titre, "lot_id": b.lot_id, "statut": b.statut} for b in biens],
        "indicateurs": {
            "equipements": len(eqs),
            "a_surveiller": sum(1 for e in eqs if e.etat == "a_surveiller"),
            "defaillants": sum(1 for e in eqs if e.etat in ("defaillant", "hors_service")),
            "garanties_expirees": sum(1 for e in eqs if e.garantie_jusqu_au and e.garantie_jusqu_au < date.today()),
            "interventions_en_cours": len(ouvertes),
            "urgentes": sum(1 for i in ouvertes if i.priorite == "urgente"),
            "cout_maintenance_annee": float(cout_annee or 0),
        },
    }
