"""
Transactions immobilières collaboratives (backlog P3).

REZI COORDONNE les intervenants (acheteur, vendeur, agence, notaire, géomètre, expert, banque) :
il ne se substitue à aucun d'eux. Chaque étape réglementée est validée par le participant dont
c'est la responsabilité (ex. l'acte par le notaire), jamais par la plateforme.
"""
from sqlalchemy import (Column, Integer, String, Boolean, DateTime, Date, Text, JSON, Numeric, ForeignKey, Index,
                        UniqueConstraint)
from sqlalchemy.sql import func

from database import Base

ROLES_PARTICIPANT = ("acheteur", "vendeur", "agence", "notaire", "geometre", "expert", "banque", "observateur")
# Rôles qui coordonnent le dossier (invitent, créent des tâches) : jamais les experts externes seuls
COORDINATEURS = ("agence", "vendeur")
STATUTS_OFFRE = ("soumise", "contre_offre", "acceptee", "refusee", "retiree", "expiree")
STATUTS_TRANSACTION = ("en_cours", "suspendue", "finalisee", "annulee")
STATUTS_ETAPE = ("a_venir", "en_cours", "validee", "sautee")

# Déroulé par défaut d'une vente (configurable par organisation : table modeles_workflow)
ETAPES_VENTE = [
    {"code": "prise_contact", "libelle": "Prise de contact", "validateur": "agence"},
    {"code": "interet", "libelle": "Manifestation d'intérêt", "validateur": "acheteur"},
    {"code": "offre", "libelle": "Offre d'achat", "validateur": "acheteur"},
    {"code": "negociation", "libelle": "Négociation", "validateur": "vendeur"},
    {"code": "accord_principe", "libelle": "Accord de principe", "validateur": "vendeur"},
    {"code": "verification_fonciere", "libelle": "Vérification des documents fonciers", "validateur": "notaire",
     "documents_requis": ["titre_foncier"]},
    {"code": "geometre", "libelle": "Intervention de l'expert-géomètre", "validateur": "geometre",
     "documents_requis": ["plan_bornage"]},
    {"code": "expertise", "libelle": "Expertise immobilière", "validateur": "expert", "documents_requis": ["rapport_expertise"]},
    {"code": "financement", "libelle": "Validation du financement bancaire", "validateur": "banque",
     "documents_requis": ["accord_pret"], "facultative": True},
    {"code": "dossier_notarial", "libelle": "Constitution du dossier notarial", "validateur": "notaire"},
    {"code": "signature", "libelle": "Signature", "validateur": "notaire", "documents_requis": ["acte_signe"]},
    {"code": "paiement", "libelle": "Paiement", "validateur": "vendeur"},
    {"code": "cloture", "libelle": "Clôture de la transaction", "validateur": "notaire"},
]
TYPES_DOCUMENT_TX = ("titre_foncier", "acd", "plan_bornage", "rapport_expertise", "accord_pret", "offre_signee",
                     "compromis", "acte_signe", "piece_identite", "justificatif_paiement", "autre")


class Offre(Base):
    __tablename__ = "offres"

    id = Column(Integer, primary_key=True)
    bien_id = Column(Integer, ForeignKey("biens.id"), nullable=False)
    auteur_id = Column(Integer, ForeignKey("users.id"), nullable=False)      # acheteur (ou vendeur pour une contre-offre)
    acheteur_id = Column(Integer, ForeignKey("users.id"), nullable=False)    # l'acheteur de la négociation
    parent_id = Column(Integer, ForeignKey("offres.id"))                     # offre à laquelle on répond
    cote = Column(String(10), nullable=False)                                 # acheteur | vendeur (qui propose)
    montant = Column(Numeric(16, 2), nullable=False)
    devise = Column(String(3), nullable=False, default="XOF", server_default="XOF")
    financement = Column(String(20))                                          # comptant | credit | mixte
    conditions = Column(Text)
    valable_jusqu_au = Column(Date)
    statut = Column(String(20), nullable=False, default="soumise")
    repondu_par = Column(Integer, ForeignKey("users.id"))
    repondu_le = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_offres_bien", "bien_id"), Index("ix_offres_acheteur", "acheteur_id"))


class ModeleWorkflow(Base):
    __tablename__ = "modeles_workflow"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"))
    nom = Column(String(200), nullable=False)
    type_operation = Column(String(20), nullable=False, default="vente")
    etapes = Column(JSON, nullable=False)     # [{code, libelle, validateur, documents_requis?, facultative?}]
    actif = Column(Boolean, nullable=False, default=True, server_default="true")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True)
    reference = Column(String(30), nullable=False, unique=True)       # TX-2026-000001
    bien_id = Column(Integer, ForeignKey("biens.id"), nullable=False)
    offre_id = Column(Integer, ForeignKey("offres.id"))
    organisation_id = Column(Integer, ForeignKey("organisations.id"))
    modele_id = Column(Integer, ForeignKey("modeles_workflow.id"))
    type_operation = Column(String(20), nullable=False, default="vente")
    montant = Column(Numeric(16, 2))
    devise = Column(String(3), nullable=False, default="XOF", server_default="XOF")
    statut = Column(String(20), nullable=False, default="en_cours")
    cree_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    cloturee_le = Column(DateTime(timezone=True))
    motif_annulation = Column(String(300))


class EtapeTransaction(Base):
    __tablename__ = "etapes_transaction"

    id = Column(Integer, primary_key=True)
    transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=False)
    ordre = Column(Integer, nullable=False)
    code = Column(String(50), nullable=False)
    libelle = Column(String(200), nullable=False)
    validateur = Column(String(20), nullable=False)          # rôle participant habilité à valider
    documents_requis = Column(JSON)
    facultative = Column(Boolean, nullable=False, default=False, server_default="false")
    statut = Column(String(20), nullable=False, default="a_venir")
    echeance = Column(Date)
    validee_par = Column(Integer, ForeignKey("users.id"))
    validee_le = Column(DateTime(timezone=True))
    commentaire = Column(Text)

    __table_args__ = (UniqueConstraint("transaction_id", "code", name="uq_etape_transaction_code"),
                      Index("ix_etapes_transaction", "transaction_id"))


class Participant(Base):
    __tablename__ = "participants_transaction"

    id = Column(Integer, primary_key=True)
    transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    role = Column(String(20), nullable=False)
    organisation_id = Column(Integer, ForeignKey("organisations.id"))   # étude notariale, banque, cabinet…
    acces_confidentiel = Column(Boolean, nullable=False, default=False, server_default="false")
    actif = Column(Boolean, nullable=False, default=True, server_default="true")
    invite_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("transaction_id", "user_id", "role", name="uq_participant_role"),
                      Index("ix_participants_user", "user_id"))


class DocumentTransaction(Base):
    """Document du dossier, PRIVÉ. `roles_autorises` vide = visible de tous les participants."""
    __tablename__ = "documents_transaction"

    id = Column(Integer, primary_key=True)
    transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=False)
    etape_code = Column(String(50))
    type = Column(String(40), nullable=False)
    nom = Column(String(200), nullable=False)
    chemin = Column(String, nullable=False)
    taille = Column(Integer)
    roles_autorises = Column(JSON)
    depose_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_documents_transaction", "transaction_id"),)


class TacheTransaction(Base):
    __tablename__ = "taches_transaction"

    id = Column(Integer, primary_key=True)
    transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=False)
    etape_code = Column(String(50))
    titre = Column(String(200), nullable=False)
    role_assigne = Column(String(20))
    user_assigne = Column(Integer, ForeignKey("users.id"))
    echeance = Column(Date)
    statut = Column(String(20), nullable=False, default="a_faire")     # a_faire | faite
    faite_par = Column(Integer, ForeignKey("users.id"))
    faite_le = Column(DateTime(timezone=True))
    cree_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_taches_transaction", "transaction_id"),)


class MessageTransaction(Base):
    """Fil de discussion du dossier, visible de tous les participants ; messages système inclus."""
    __tablename__ = "messages_transaction"

    id = Column(Integer, primary_key=True)
    transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=False)
    auteur_id = Column(Integer, ForeignKey("users.id"))    # vide = message système
    contenu = Column(Text, nullable=False)
    systeme = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_messages_transaction", "transaction_id"),)
