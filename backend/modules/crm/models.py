"""CRM immobilier (backlog P3) — toutes les données appartiennent à une organisation."""
from sqlalchemy import (Column, Integer, String, Boolean, DateTime, Date, Text, JSON, Numeric, ForeignKey, Index)
from sqlalchemy.sql import func

from database import Base

TYPES_CLIENT = ("prospect", "acheteur", "locataire", "vendeur", "proprietaire", "investisseur")
STATUTS_LEAD = ("nouveau", "contacte", "qualifie", "converti", "perdu")
ETAPES_OPPORTUNITE = ("decouverte", "visite", "offre", "negociation", "accord", "gagnee", "perdue")
TYPES_INTERACTION = ("appel", "email", "whatsapp", "sms", "reunion", "visite", "note")
TYPES_RDV = ("visite", "reunion", "signature", "appel")
STATUTS_RDV = ("planifie", "realise", "annule", "absent")


class Client(Base):
    __tablename__ = "crm_clients"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"), nullable=False)
    types = Column(JSON, nullable=False)                 # liste de TYPES_CLIENT
    nom = Column(String(120))
    prenom = Column(String(120))
    raison_sociale = Column(String(200))
    email = Column(String(200))
    telephone = Column(String(40))
    whatsapp = Column(String(40))
    ville = Column(String(100))
    source = Column(String(50))                          # site, appel, recommandation, salon…
    agent_id = Column(Integer, ForeignKey("users.id"))   # agent responsable
    user_id = Column(Integer, ForeignKey("users.id"))    # compte REZI de la personne, s'il existe
    notes = Column(Text)
    consentement_contact = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    archived_at = Column(DateTime(timezone=True))

    __table_args__ = (Index("ix_crm_clients_org", "organisation_id"),)


class Lead(Base):
    """Demande entrante, pas encore qualifiée."""
    __tablename__ = "crm_leads"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"), nullable=False)
    client_id = Column(Integer, ForeignKey("crm_clients.id"), nullable=False)
    bien_id = Column(Integer, ForeignKey("biens.id"))
    agent_id = Column(Integer, ForeignKey("users.id"))
    statut = Column(String(20), nullable=False, default="nouveau")
    source = Column(String(50))
    message = Column(Text)
    besoin = Column(JSON)       # mode, type_bien, budget_min, budget_max, devise, villes, chambres_min…
    motif_perte = Column(String(300))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (Index("ix_crm_leads_org_statut", "organisation_id", "statut"),)


class Opportunite(Base):
    """Affaire qualifiée : un client, (souvent) un bien, une étape du pipeline."""
    __tablename__ = "crm_opportunites"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"), nullable=False)
    client_id = Column(Integer, ForeignKey("crm_clients.id"), nullable=False)
    lead_id = Column(Integer, ForeignKey("crm_leads.id"))
    bien_id = Column(Integer, ForeignKey("biens.id"))
    agent_id = Column(Integer, ForeignKey("users.id"))
    titre = Column(String(200), nullable=False)
    type_operation = Column(String(30), nullable=False, default="vente")   # vente | location
    etape = Column(String(20), nullable=False, default="decouverte")
    montant_estime = Column(Numeric(16, 2))
    devise = Column(String(3), nullable=False, default="XOF", server_default="XOF")
    probabilite = Column(Integer)                     # %
    date_cloture_prevue = Column(Date)
    date_cloture = Column(DateTime(timezone=True))
    montant_final = Column(Numeric(16, 2))
    commission = Column(Numeric(16, 2))
    motif_perte = Column(String(300))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (Index("ix_crm_opportunites_org_etape", "organisation_id", "etape"),)


class Interaction(Base):
    __tablename__ = "crm_interactions"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"), nullable=False)
    client_id = Column(Integer, ForeignKey("crm_clients.id"), nullable=False)
    lead_id = Column(Integer, ForeignKey("crm_leads.id"))
    opportunite_id = Column(Integer, ForeignKey("crm_opportunites.id"))
    type = Column(String(20), nullable=False)
    contenu = Column(Text)
    date = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    auteur_id = Column(Integer, ForeignKey("users.id"))

    __table_args__ = (Index("ix_crm_interactions_client", "client_id"),)


class RendezVous(Base):
    """Rendez-vous ; une VISITE de bien est un rendez-vous de type « visite » avec son compte rendu."""
    __tablename__ = "crm_rendez_vous"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"), nullable=False)
    client_id = Column(Integer, ForeignKey("crm_clients.id"), nullable=False)
    bien_id = Column(Integer, ForeignKey("biens.id"))
    opportunite_id = Column(Integer, ForeignKey("crm_opportunites.id"))
    agent_id = Column(Integer, ForeignKey("users.id"))
    type = Column(String(20), nullable=False, default="visite")
    debut = Column(DateTime(timezone=True), nullable=False)
    fin = Column(DateTime(timezone=True))
    lieu = Column(String(300))
    statut = Column(String(20), nullable=False, default="planifie")
    compte_rendu = Column(Text)
    interet_client = Column(String(20))              # fort | moyen | faible | aucun (après une visite)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_crm_rdv_org_debut", "organisation_id", "debut"),)


class Relance(Base):
    __tablename__ = "crm_relances"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"), nullable=False)
    client_id = Column(Integer, ForeignKey("crm_clients.id"))
    lead_id = Column(Integer, ForeignKey("crm_leads.id"))
    opportunite_id = Column(Integer, ForeignKey("crm_opportunites.id"))
    agent_id = Column(Integer, ForeignKey("users.id"))
    titre = Column(String(200), nullable=False)
    echeance = Column(DateTime(timezone=True), nullable=False)
    faite = Column(Boolean, nullable=False, default=False, server_default="false")
    faite_le = Column(DateTime(timezone=True))
    rappel_envoye_le = Column(DateTime(timezone=True))   # rappel automatique à l'échéance (une seule fois)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_crm_relances_org_echeance", "organisation_id", "echeance"),)
