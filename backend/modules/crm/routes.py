"""
API CRM : /api/crm

Toutes les routes portent sur UNE organisation (`organisation_id`) : lecture pour tout membre,
écriture pour les rôles de gestion (responsable, administrateur, agent).
Une route publique, /api/crm/contact, reçoit les demandes des visiteurs sur un bien.
"""
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from modules.biens.models import Bien
from modules.commun import Montant
from modules.crm.models import (Client, Lead, Opportunite, Interaction, RendezVous, Relance, TYPES_CLIENT,
                                STATUTS_LEAD, ETAPES_OPPORTUNITE, TYPES_INTERACTION, TYPES_RDV, STATUTS_RDV)
from modules.organisations.acces import exiger, GESTION
from modules.organisations.models import ROLES_MEMBRE, MembreOrganisation
from routers.auth import get_current_active_user
from services import idempotence
from services.audit import journaliser
from services.limitation import limiter, noter
from services.notifications import notifier

router = APIRouter()


def _lecture(db, user, org_id):
    return exiger(db, user, org_id, roles=ROLES_MEMBRE)


def _ecriture(db, user, org_id):
    return exiger(db, user, org_id, roles=GESTION)


def _dans_org(db, modele, obj_id, org_id, libelle):
    o = db.query(modele).filter(modele.id == obj_id, modele.organisation_id == org_id).first()
    if not o:
        raise HTTPException(404, f"{libelle} introuvable")
    return o


def _verifier_agent(db, org_id, agent_id):
    if agent_id and not db.query(MembreOrganisation).filter(
            MembreOrganisation.organisation_id == org_id, MembreOrganisation.user_id == agent_id,
            MembreOrganisation.actif.is_(True)).first():
        raise HTTPException(400, "L'agent doit être membre de l'organisation")


def _verifier_bien(db, bien_id):
    if bien_id and not db.query(Bien).filter(Bien.id == bien_id).first():
        raise HTTPException(400, "bien_id inconnu")


# ══ Clients ══
class ClientIn(BaseModel):
    types: List[str] = Field(default_factory=lambda: ["prospect"])
    nom: Optional[str] = Field(None, max_length=120)
    prenom: Optional[str] = Field(None, max_length=120)
    raison_sociale: Optional[str] = Field(None, max_length=200)
    email: Optional[EmailStr] = None
    telephone: Optional[str] = Field(None, max_length=40)
    whatsapp: Optional[str] = Field(None, max_length=40)
    ville: Optional[str] = Field(None, max_length=100)
    source: Optional[str] = Field(None, max_length=50)
    agent_id: Optional[int] = None
    notes: Optional[str] = Field(None, max_length=5000)
    consentement_contact: bool = False

    @field_validator("types")
    @classmethod
    def _types(cls, v):
        if not v or any(t not in TYPES_CLIENT for t in v):
            raise ValueError(f"types : {', '.join(TYPES_CLIENT)}")
        return sorted(set(v))

    @model_validator(mode="after")
    def _identite(self):
        if not (self.nom or self.raison_sociale) or not (self.email or self.telephone or self.whatsapp):
            raise ValueError("Un nom (ou une raison sociale) et un moyen de contact sont requis")
        return self


class ClientOut(ClientIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    organisation_id: int
    user_id: Optional[int] = None
    created_at: Optional[datetime] = None

    @model_validator(mode="after")
    def _identite(self):
        return self


@router.post("/{org_id}/clients", response_model=ClientOut)
def creer_client(org_id: int, data: ClientIn, request: Request, user: User = Depends(get_current_active_user),
                 db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    existant = idempotence.deja_cree(db, request, user.id, "crm_client")
    if existant and (c := db.query(Client).filter(Client.id == existant, Client.organisation_id == org_id).first()):
        return c
    _verifier_agent(db, org_id, data.agent_id)
    c = Client(organisation_id=org_id, **data.model_dump())
    c.agent_id = c.agent_id or user.id
    db.add(c)
    db.flush()
    if not idempotence.memoriser(db, request, user.id, "crm_client", c.id):
        db.rollback()
        return db.query(Client).filter(Client.id == idempotence.deja_cree(db, request, user.id, "crm_client")).first()
    db.commit()
    db.refresh(c)
    journaliser(db, user, "crm.client_cree", "crm_client", c.id, None, request)
    return c


@router.get("/{org_id}/clients", response_model=List[ClientOut])
def lister_clients(org_id: int, type: Optional[str] = None, q: Optional[str] = None, agent_id: Optional[int] = None,
                   limit: int = 100, offset: int = 0, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _lecture(db, user, org_id)
    qy = db.query(Client).filter(Client.organisation_id == org_id, Client.archived_at.is_(None))
    if q:
        s = f"%{q}%"
        qy = qy.filter(or_(Client.nom.ilike(s), Client.prenom.ilike(s), Client.raison_sociale.ilike(s),
                           Client.email.ilike(s), Client.telephone.ilike(s)))
    if agent_id:
        qy = qy.filter(Client.agent_id == agent_id)
    clients = qy.order_by(Client.id.desc()).offset(offset).limit(min(limit, 500)).all()
    return [c for c in clients if not type or type in (c.types or [])]


@router.put("/{org_id}/clients/{client_id}", response_model=ClientOut)
def modifier_client(org_id: int, client_id: int, data: ClientIn, user: User = Depends(get_current_active_user),
                    db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    c = _dans_org(db, Client, client_id, org_id, "Client")
    _verifier_agent(db, org_id, data.agent_id)
    for k, v in data.model_dump().items():
        setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return c


@router.get("/{org_id}/clients/{client_id}/fiche")
def fiche_client(org_id: int, client_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Fiche centralisée : identité + prospects, opportunités, rendez-vous, interactions, relances, chronologie."""
    _lecture(db, user, org_id)
    c = _dans_org(db, Client, client_id, org_id, "Client")
    leads = db.query(Lead).filter(Lead.client_id == c.id).order_by(Lead.id.desc()).all()
    opps = db.query(Opportunite).filter(Opportunite.client_id == c.id).order_by(Opportunite.id.desc()).all()
    rdvs = db.query(RendezVous).filter(RendezVous.client_id == c.id).order_by(RendezVous.debut.desc()).all()
    inters = db.query(Interaction).filter(Interaction.client_id == c.id).order_by(Interaction.date.desc()).all()
    relances = db.query(Relance).filter(Relance.client_id == c.id).order_by(Relance.echeance).all()
    chrono = sorted(
        [{"date": i.date, "type": f"interaction.{i.type}", "texte": i.contenu} for i in inters]
        + [{"date": r.debut, "type": f"rendez_vous.{r.type}", "texte": f"{r.statut} — {r.compte_rendu or r.lieu or ''}"} for r in rdvs]
        + [{"date": o.created_at, "type": "opportunite", "texte": f"{o.titre} ({o.etape})"} for o in opps]
        + [{"date": ld.created_at, "type": "lead", "texte": ld.message or ld.source or ""} for ld in leads],
        key=lambda e: e["date"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    return {
        "client": ClientOut.model_validate(c).model_dump(mode="json"),
        "leads": [LeadOut.model_validate(x).model_dump(mode="json") for x in leads],
        "opportunites": [OpportuniteOut.model_validate(x).model_dump(mode="json") for x in opps],
        "rendez_vous": [RdvOut.model_validate(x).model_dump(mode="json") for x in rdvs],
        "interactions": [InteractionOut.model_validate(x).model_dump(mode="json") for x in inters],
        "relances": [RelanceOut.model_validate(x).model_dump(mode="json") for x in relances],
        "chronologie": [{**e, "date": e["date"].isoformat() if e["date"] else None} for e in chrono],
    }


# ══ Prospects (leads) ══
class LeadIn(BaseModel):
    client_id: int
    bien_id: Optional[int] = None
    agent_id: Optional[int] = None
    source: Optional[str] = Field(None, max_length=50)
    message: Optional[str] = Field(None, max_length=5000)
    besoin: Optional[dict] = None


class LeadOut(LeadIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    organisation_id: int
    statut: str
    motif_perte: Optional[str] = None
    created_at: Optional[datetime] = None


@router.post("/{org_id}/leads", response_model=LeadOut)
def creer_lead(org_id: int, data: LeadIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    _dans_org(db, Client, data.client_id, org_id, "Client")
    _verifier_bien(db, data.bien_id)
    _verifier_agent(db, org_id, data.agent_id)
    ld = Lead(organisation_id=org_id, **data.model_dump(), statut="nouveau")
    ld.agent_id = ld.agent_id or user.id
    db.add(ld)
    db.commit()
    db.refresh(ld)
    return ld


@router.get("/{org_id}/leads", response_model=List[LeadOut])
def lister_leads(org_id: int, statut: Optional[str] = None, agent_id: Optional[int] = None,
                 user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _lecture(db, user, org_id)
    q = db.query(Lead).filter(Lead.organisation_id == org_id)
    if statut:
        q = q.filter(Lead.statut == statut)
    if agent_id:
        q = q.filter(Lead.agent_id == agent_id)
    return q.order_by(Lead.id.desc()).limit(500).all()


class LeadStatut(BaseModel):
    statut: str
    motif_perte: Optional[str] = Field(None, max_length=300)
    agent_id: Optional[int] = None


@router.post("/{org_id}/leads/{lead_id}/statut", response_model=LeadOut)
def statut_lead(org_id: int, lead_id: int, data: LeadStatut, user: User = Depends(get_current_active_user),
                db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    ld = _dans_org(db, Lead, lead_id, org_id, "Prospect")
    if data.statut not in STATUTS_LEAD or data.statut == "converti":
        raise HTTPException(400, "Statut : nouveau, contacte, qualifie, perdu (la conversion se fait par /convertir)")
    if data.statut == "perdu" and not data.motif_perte:
        raise HTTPException(400, "Indiquez le motif de perte")
    if ld.statut == "converti":
        raise HTTPException(400, "Prospect déjà converti en opportunité")
    _verifier_agent(db, org_id, data.agent_id)
    ld.statut, ld.motif_perte = data.statut, data.motif_perte
    if data.agent_id:
        ld.agent_id = data.agent_id
    db.commit()
    db.refresh(ld)
    return ld


class Conversion(BaseModel):
    titre: str = Field(..., min_length=3, max_length=200)
    type_operation: str = "vente"
    montant_estime: Optional[Montant] = Field(None, ge=0)
    devise: str = "XOF"
    probabilite: Optional[int] = Field(None, ge=0, le=100)
    date_cloture_prevue: Optional[date] = None


# ══ Opportunités ══
class OpportuniteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    organisation_id: int
    client_id: int
    lead_id: Optional[int] = None
    bien_id: Optional[int] = None
    agent_id: Optional[int] = None
    titre: str
    type_operation: str
    etape: str
    montant_estime: Optional[Montant] = None
    devise: str
    probabilite: Optional[int] = None
    date_cloture_prevue: Optional[date] = None
    date_cloture: Optional[datetime] = None
    montant_final: Optional[Montant] = None
    commission: Optional[Montant] = None
    motif_perte: Optional[str] = None
    created_at: Optional[datetime] = None


@router.post("/{org_id}/leads/{lead_id}/convertir", response_model=OpportuniteOut)
def convertir_lead(org_id: int, lead_id: int, data: Conversion, request: Request,
                   user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    ld = _dans_org(db, Lead, lead_id, org_id, "Prospect")
    if ld.statut in ("converti", "perdu"):
        raise HTTPException(400, f"Prospect déjà {ld.statut}")
    if data.type_operation not in ("vente", "location"):
        raise HTTPException(400, "type_operation : vente ou location")
    o = Opportunite(organisation_id=org_id, client_id=ld.client_id, lead_id=ld.id, bien_id=ld.bien_id,
                    agent_id=ld.agent_id or user.id, **data.model_dump())
    ld.statut = "converti"
    db.add(o)
    c = db.query(Client).filter(Client.id == ld.client_id).first()
    if c and "prospect" in (c.types or []):
        c.types = sorted(set([t for t in c.types if t != "prospect"] + ["acheteur" if data.type_operation == "vente" else "locataire"]))
    db.commit()
    db.refresh(o)
    journaliser(db, user, "crm.lead_converti", "crm_opportunite", o.id, {"lead_id": ld.id}, request)
    return o


class OpportuniteIn(Conversion):
    client_id: int
    bien_id: Optional[int] = None
    agent_id: Optional[int] = None


@router.post("/{org_id}/opportunites", response_model=OpportuniteOut)
def creer_opportunite(org_id: int, data: OpportuniteIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    _dans_org(db, Client, data.client_id, org_id, "Client")
    _verifier_bien(db, data.bien_id)
    _verifier_agent(db, org_id, data.agent_id)
    o = Opportunite(organisation_id=org_id, **data.model_dump())
    o.agent_id = o.agent_id or user.id
    db.add(o)
    db.commit()
    db.refresh(o)
    return o


@router.get("/{org_id}/opportunites", response_model=List[OpportuniteOut])
def pipeline(org_id: int, etape: Optional[str] = None, agent_id: Optional[int] = None,
             user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _lecture(db, user, org_id)
    q = db.query(Opportunite).filter(Opportunite.organisation_id == org_id)
    if etape:
        q = q.filter(Opportunite.etape == etape)
    if agent_id:
        q = q.filter(Opportunite.agent_id == agent_id)
    return q.order_by(Opportunite.id.desc()).limit(500).all()


class EtapeIn(BaseModel):
    etape: str
    montant_final: Optional[Montant] = Field(None, ge=0)
    commission: Optional[Montant] = Field(None, ge=0)
    motif_perte: Optional[str] = Field(None, max_length=300)
    probabilite: Optional[int] = Field(None, ge=0, le=100)


@router.post("/{org_id}/opportunites/{opp_id}/etape", response_model=OpportuniteOut)
def changer_etape(org_id: int, opp_id: int, data: EtapeIn, request: Request,
                  user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    o = _dans_org(db, Opportunite, opp_id, org_id, "Opportunité")
    if data.etape not in ETAPES_OPPORTUNITE:
        raise HTTPException(400, f"Étape : {', '.join(ETAPES_OPPORTUNITE)}")
    if o.etape in ("gagnee", "perdue"):
        raise HTTPException(400, f"Opportunité déjà {o.etape}")
    if data.etape == "gagnee" and data.montant_final is None:
        raise HTTPException(400, "Indiquez le montant final de l'affaire")
    if data.etape == "perdue" and not data.motif_perte:
        raise HTTPException(400, "Indiquez le motif de perte")
    ancien = o.etape
    o.etape = data.etape
    for k in ("montant_final", "commission", "motif_perte", "probabilite"):
        if getattr(data, k) is not None:
            setattr(o, k, getattr(data, k))
    if data.etape in ("gagnee", "perdue"):
        o.date_cloture = datetime.now(timezone.utc)
        o.probabilite = 100 if data.etape == "gagnee" else 0
    db.commit()
    db.refresh(o)
    journaliser(db, user, "crm.opportunite_etape", "crm_opportunite", o.id, {"avant": ancien, "apres": o.etape}, request)
    return o


# ══ Interactions ══
class InteractionIn(BaseModel):
    client_id: int
    type: str
    contenu: Optional[str] = Field(None, max_length=10000)
    lead_id: Optional[int] = None
    opportunite_id: Optional[int] = None
    date: Optional[datetime] = None

    @field_validator("type")
    @classmethod
    def _t(cls, v):
        if v not in TYPES_INTERACTION:
            raise ValueError(f"type : {', '.join(TYPES_INTERACTION)}")
        return v


class InteractionOut(InteractionIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    auteur_id: Optional[int] = None


@router.post("/{org_id}/interactions", response_model=InteractionOut)
def ajouter_interaction(org_id: int, data: InteractionIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    _dans_org(db, Client, data.client_id, org_id, "Client")
    if data.lead_id:
        _dans_org(db, Lead, data.lead_id, org_id, "Prospect")
    if data.opportunite_id:
        _dans_org(db, Opportunite, data.opportunite_id, org_id, "Opportunité")
    valeurs = data.model_dump()
    if valeurs["date"] is None:
        valeurs.pop("date")
    i = Interaction(organisation_id=org_id, auteur_id=user.id, **valeurs)
    db.add(i)
    ld = db.query(Lead).filter(Lead.id == data.lead_id).first() if data.lead_id else None
    if ld and ld.statut == "nouveau":
        ld.statut = "contacte"
    db.commit()
    db.refresh(i)
    return i


# ══ Rendez-vous et visites ══
class RdvIn(BaseModel):
    client_id: int
    type: str = "visite"
    debut: datetime
    fin: Optional[datetime] = None
    lieu: Optional[str] = Field(None, max_length=300)
    bien_id: Optional[int] = None
    opportunite_id: Optional[int] = None
    agent_id: Optional[int] = None

    @model_validator(mode="after")
    def _coherent(self):
        if self.type not in TYPES_RDV:
            raise ValueError(f"type : {', '.join(TYPES_RDV)}")
        if self.fin and self.fin <= self.debut:
            raise ValueError("La fin doit suivre le début")
        if self.type == "visite" and not self.bien_id:
            raise ValueError("Une visite porte sur un bien (bien_id)")
        return self


class RdvOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    client_id: int
    type: str
    debut: datetime
    fin: Optional[datetime] = None
    lieu: Optional[str] = None
    bien_id: Optional[int] = None
    opportunite_id: Optional[int] = None
    agent_id: Optional[int] = None
    statut: str
    compte_rendu: Optional[str] = None
    interet_client: Optional[str] = None


@router.post("/{org_id}/rendez-vous", response_model=RdvOut)
def planifier(org_id: int, data: RdvIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    c = _dans_org(db, Client, data.client_id, org_id, "Client")
    _verifier_bien(db, data.bien_id)
    _verifier_agent(db, org_id, data.agent_id)
    agent = data.agent_id or user.id
    fin = data.fin or data.debut + timedelta(hours=1)
    conflit = db.query(RendezVous).filter(
        RendezVous.agent_id == agent, RendezVous.statut == "planifie",
        RendezVous.debut < fin, func.coalesce(RendezVous.fin, RendezVous.debut + timedelta(hours=1)) > data.debut).first()
    if conflit:
        raise HTTPException(400, "L'agent a déjà un rendez-vous sur ce créneau")
    r = RendezVous(organisation_id=org_id, **{**data.model_dump(), "fin": fin, "agent_id": agent})
    db.add(r)
    if data.opportunite_id:
        o = _dans_org(db, Opportunite, data.opportunite_id, org_id, "Opportunité")
        if data.type == "visite" and o.etape == "decouverte":
            o.etape = "visite"
    db.commit()
    db.refresh(r)
    if c.user_id:
        notifier(db, c.user_id, "rendez_vous", "Rendez-vous planifié",
                 f"{data.type.capitalize()} le {data.debut:%d/%m/%Y à %H:%M}" + (f" — {data.lieu}" if data.lieu else ""),
                 action="crm", donnees={"rendez_vous_id": r.id})
    return r


@router.get("/{org_id}/rendez-vous", response_model=List[RdvOut])
def agenda(org_id: int, debut: Optional[datetime] = None, fin: Optional[datetime] = None, agent_id: Optional[int] = None,
           user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _lecture(db, user, org_id)
    q = db.query(RendezVous).filter(RendezVous.organisation_id == org_id)
    if debut:
        q = q.filter(RendezVous.debut >= debut)
    if fin:
        q = q.filter(RendezVous.debut < fin)
    if agent_id:
        q = q.filter(RendezVous.agent_id == agent_id)
    return q.order_by(RendezVous.debut).limit(1000).all()


class CompteRendu(BaseModel):
    statut: str
    compte_rendu: Optional[str] = Field(None, max_length=10000)
    interet_client: Optional[str] = None


@router.post("/{org_id}/rendez-vous/{rdv_id}/compte-rendu", response_model=RdvOut)
def compte_rendu(org_id: int, rdv_id: int, data: CompteRendu, user: User = Depends(get_current_active_user),
                 db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    r = _dans_org(db, RendezVous, rdv_id, org_id, "Rendez-vous")
    if data.statut not in STATUTS_RDV:
        raise HTTPException(400, f"Statut : {', '.join(STATUTS_RDV)}")
    if data.interet_client and data.interet_client not in ("fort", "moyen", "faible", "aucun"):
        raise HTTPException(400, "interet_client : fort, moyen, faible, aucun")
    r.statut, r.compte_rendu, r.interet_client = data.statut, data.compte_rendu, data.interet_client
    if data.statut == "realise":
        db.add(Interaction(organisation_id=org_id, client_id=r.client_id, opportunite_id=r.opportunite_id,
                           type="visite" if r.type == "visite" else "reunion", auteur_id=user.id,
                           contenu=data.compte_rendu))
    db.commit()
    db.refresh(r)
    return r


# ══ Relances ══
class RelanceIn(BaseModel):
    titre: str = Field(..., min_length=2, max_length=200)
    echeance: datetime
    client_id: Optional[int] = None
    lead_id: Optional[int] = None
    opportunite_id: Optional[int] = None
    agent_id: Optional[int] = None


class RelanceOut(RelanceIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    faite: bool
    faite_le: Optional[datetime] = None


@router.post("/{org_id}/relances", response_model=RelanceOut)
def creer_relance(org_id: int, data: RelanceIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    for modele, val, lib in ((Client, data.client_id, "Client"), (Lead, data.lead_id, "Prospect"),
                             (Opportunite, data.opportunite_id, "Opportunité")):
        if val:
            _dans_org(db, modele, val, org_id, lib)
    _verifier_agent(db, org_id, data.agent_id)
    r = Relance(organisation_id=org_id, **data.model_dump())
    r.agent_id = r.agent_id or user.id
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


@router.get("/{org_id}/relances", response_model=List[RelanceOut])
def relances(org_id: int, a_faire: bool = True, en_retard: bool = False, agent_id: Optional[int] = None,
             user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _lecture(db, user, org_id)
    q = db.query(Relance).filter(Relance.organisation_id == org_id)
    if a_faire:
        q = q.filter(Relance.faite.is_(False))
    if en_retard:
        q = q.filter(Relance.echeance < datetime.now(timezone.utc))
    if agent_id:
        q = q.filter(Relance.agent_id == agent_id)
    return q.order_by(Relance.echeance).all()


@router.post("/{org_id}/relances/{relance_id}/faite", response_model=RelanceOut)
def relance_faite(org_id: int, relance_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _ecriture(db, user, org_id)
    r = _dans_org(db, Relance, relance_id, org_id, "Relance")
    r.faite, r.faite_le = True, datetime.now(timezone.utc)
    db.commit()
    db.refresh(r)
    return r


# ══ Tableau de bord ══
@router.get("/{org_id}/tableau-de-bord")
def tableau_de_bord(org_id: int, debut: Optional[date] = None, fin: Optional[date] = None,
                    user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Indicateurs calculés sur les données réelles de l'organisation (période optionnelle)."""
    _lecture(db, user, org_id)
    debut_dt = datetime.combine(debut, datetime.min.time(), tzinfo=timezone.utc) if debut else None
    fin_dt = datetime.combine(fin + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc) if fin else None

    def periode(q, col):
        if debut_dt:
            q = q.filter(col >= debut_dt)
        if fin_dt:
            q = q.filter(col < fin_dt)
        return q

    leads = periode(db.query(Lead).filter(Lead.organisation_id == org_id), Lead.created_at)
    rdv = periode(db.query(RendezVous).filter(RendezVous.organisation_id == org_id, RendezVous.type == "visite"), RendezVous.debut)
    opp = db.query(Opportunite).filter(Opportunite.organisation_id == org_id)
    gagnees = periode(opp.filter(Opportunite.etape == "gagnee"), Opportunite.date_cloture)
    nb_leads = leads.count()
    nb_gagnees = gagnees.count()
    ca = gagnees.with_entities(func.coalesce(func.sum(Opportunite.commission), 0), func.coalesce(func.sum(Opportunite.montant_final), 0)).one()

    agents = {}
    for m in db.query(MembreOrganisation).filter(MembreOrganisation.organisation_id == org_id, MembreOrganisation.actif.is_(True)).all():
        agents[m.user_id] = {"user_id": m.user_id, "nom": f"{m.user.prenom} {m.user.nom}", "leads": 0,
                             "visites_realisees": 0, "affaires_gagnees": 0, "volume": 0, "commissions": 0}
    for aid, n in leads.with_entities(Lead.agent_id, func.count()).group_by(Lead.agent_id).all():
        if aid in agents:
            agents[aid]["leads"] = n
    for aid, n in rdv.filter(RendezVous.statut == "realise").with_entities(RendezVous.agent_id, func.count()).group_by(RendezVous.agent_id).all():
        if aid in agents:
            agents[aid]["visites_realisees"] = n
    for aid, n, vol, com in gagnees.with_entities(Opportunite.agent_id, func.count(), func.coalesce(func.sum(Opportunite.montant_final), 0),
                                                  func.coalesce(func.sum(Opportunite.commission), 0)).group_by(Opportunite.agent_id).all():
        if aid in agents:
            agents[aid].update(affaires_gagnees=n, volume=float(vol), commissions=float(com))

    return {
        "prospects": leads.filter(Lead.statut.in_(("nouveau", "contacte", "qualifie"))).count(),
        "prospects_qualifies": leads.filter(Lead.statut == "qualifie").count(),
        "visites_programmees": rdv.filter(RendezVous.statut == "planifie").count(),
        "visites_realisees": rdv.filter(RendezVous.statut == "realise").count(),
        "offres_en_cours": opp.filter(Opportunite.etape.in_(("offre", "negociation"))).count(),
        # Dossiers du module transactions (accords en cours de formalisation / clôturés)
        "transactions_en_cours": _dossiers(db, org_id, "en_cours", None, None),
        "transactions_finalisees": _dossiers(db, org_id, "finalisee", debut_dt, fin_dt),
        "affaires_gagnees": nb_gagnees,
        "accords_en_cours": opp.filter(Opportunite.etape == "accord").count(),
        "chiffre_affaires_commissions": float(ca[0]),
        "volume_affaires": float(ca[1]),
        "taux_conversion_pct": round(100 * nb_gagnees / nb_leads, 1) if nb_leads else None,
        "relances_en_retard": db.query(Relance).filter(Relance.organisation_id == org_id, Relance.faite.is_(False),
                                                       Relance.echeance < datetime.now(timezone.utc)).count(),
        "agents": sorted(agents.values(), key=lambda a: -a["commissions"]),
    }



# ══ Évolution mois par mois (graphiques du tableau de bord) ══
def _mois_precedents(n: int) -> List[str]:
    """Les n derniers mois, du plus ancien au mois en cours, au format AAAA-MM."""
    a, m = datetime.now(timezone.utc).year, datetime.now(timezone.utc).month
    out = []
    for _ in range(n):
        out.append(f"{a:04d}-{m:02d}")
        m -= 1
        if m == 0:
            a, m = a - 1, 12
    return out[::-1]


def _cle_mois(v) -> Optional[str]:
    return f"{v.year:04d}-{v.month:02d}" if v else None


@router.get("/{org_id}/evolution")
def evolution(org_id: int, mois: int = 12, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Séries mensuelles RÉELLES de l'organisation (aucune valeur estimée) : demandes reçues, visites réalisées,
    affaires gagnées et commissions, ventes finalisées, loyers encaissés. Mois sans activité = 0."""
    from modules.location.models import Bail, Encaissement
    from modules.transactions.models import Transaction
    _lecture(db, user, org_id)
    mois = max(3, min(mois, 24))
    cles = _mois_precedents(mois)
    a0, m0 = map(int, cles[0].split("-"))
    debut = datetime(a0, m0, 1, tzinfo=timezone.utc)
    series = {k: {c: 0 for c in cles} for k in ("demandes", "visites", "affaires", "commissions", "ventes", "loyers")}

    def ajouter(serie, quand, valeur=1):
        c = _cle_mois(quand)
        if c in series[serie]:
            series[serie][c] += float(valeur or 0) if serie in ("commissions", "loyers") else 1

    for (q,) in db.query(Lead.created_at).filter(Lead.organisation_id == org_id, Lead.created_at >= debut):
        ajouter("demandes", q)
    for (q,) in db.query(RendezVous.debut).filter(RendezVous.organisation_id == org_id, RendezVous.type == "visite",
                                                   RendezVous.statut == "realise", RendezVous.debut >= debut):
        ajouter("visites", q)
    for q, com in db.query(Opportunite.date_cloture, Opportunite.commission).filter(
            Opportunite.organisation_id == org_id, Opportunite.etape == "gagnee", Opportunite.date_cloture >= debut):
        ajouter("affaires", q)
        ajouter("commissions", q, com)
    for (q,) in db.query(Transaction.cloturee_le).filter(Transaction.organisation_id == org_id, Transaction.statut == "finalisee",
                                                         Transaction.cloturee_le >= debut):
        ajouter("ventes", q)
    for q, montant in db.query(Encaissement.date_paiement, Encaissement.montant).join(Bail, Bail.id == Encaissement.bail_id).filter(
            Bail.organisation_id == org_id, Encaissement.date_paiement >= debut.date()):
        ajouter("loyers", q, montant)
    return {"mois": cles, "series": {k: [v[c] for c in cles] for k, v in series.items()}}

def _dossiers(db, org_id, statut, debut_dt, fin_dt):
    from modules.transactions.models import Transaction
    q = db.query(Transaction).filter(Transaction.organisation_id == org_id, Transaction.statut == statut)
    if statut == "finalisee":
        if debut_dt:
            q = q.filter(Transaction.cloturee_le >= debut_dt)
        if fin_dt:
            q = q.filter(Transaction.cloturee_le < fin_dt)
    return q.count()


# ══ Formulaire public : contacter / demander une visite pour un bien ══
class DemandeContact(BaseModel):
    bien_id: int
    nom: str = Field(..., min_length=2, max_length=120)
    email: Optional[EmailStr] = None
    telephone: Optional[str] = Field(None, max_length=40)
    message: Optional[str] = Field(None, max_length=3000)
    souhaite_visite: bool = False
    date_souhaitee: Optional[datetime] = None
    consentement_contact: bool = False

    @model_validator(mode="after")
    def _contact(self):
        if not (self.email or self.telephone):
            raise ValueError("Email ou téléphone requis")
        if not self.consentement_contact:
            raise ValueError("Votre accord pour être recontacté est nécessaire")
        return self


@router.post("/contact")
def demande_publique(data: DemandeContact, request: Request, db: Session = Depends(get_db)):
    limiter(db, request, "otp", data.email or data.telephone)   # même limite que les demandes de code
    noter(db, "otp", request, data.email or data.telephone)
    b = db.query(Bien).filter(Bien.id == data.bien_id, Bien.archived_at.is_(None),
                              Bien.statut.in_(("disponible", "sous_mandat", "sous_offre"))).first()
    if not b:
        raise HTTPException(404, "Bien introuvable")
    if not b.organisation_id:
        raise HTTPException(400, "Ce bien est proposé par un particulier : contactez-le par la messagerie REZI")
    c = None
    if data.email:
        c = db.query(Client).filter(Client.organisation_id == b.organisation_id, func.lower(Client.email) == data.email.lower()).first()
    if not c and data.telephone:
        c = db.query(Client).filter(Client.organisation_id == b.organisation_id, Client.telephone == data.telephone).first()
    if not c:
        c = Client(organisation_id=b.organisation_id, types=["prospect"], nom=data.nom, email=data.email,
                   telephone=data.telephone, source="site", consentement_contact=True)
        db.add(c)
        db.flush()
    besoin = {"visite": data.souhaite_visite, "date_souhaitee": data.date_souhaitee.isoformat() if data.date_souhaitee else None}
    ld = Lead(organisation_id=b.organisation_id, client_id=c.id, bien_id=b.id, statut="nouveau", source="site",
              message=data.message, besoin=besoin)
    db.add(ld)
    db.commit()
    for m in db.query(MembreOrganisation).filter(MembreOrganisation.organisation_id == b.organisation_id,
                                                 MembreOrganisation.actif.is_(True),
                                                 MembreOrganisation.role.in_(GESTION)).all():
        notifier(db, m.user_id, "nouveau_lead", "Demande de visite" if data.souhaite_visite else "Nouveau contact",
                 f"{data.nom} — {b.titre} ({b.reference})", action="crm", donnees={"lead_id": ld.id, "bien_id": b.id})
    return {"message": "Votre demande a été transmise à l'agence", "reference_bien": b.reference}
