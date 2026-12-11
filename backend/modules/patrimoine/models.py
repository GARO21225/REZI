"""
Jumeau numérique (Digital Twin) — représentation du bâtiment RELIÉE aux données réelles :
bâtiment → niveaux → lots (module biens) + équipements + interventions de maintenance.
Les modèles 3D (GLB/glTF) sont fournis par des prestataires (relevés, maquettes) : REZI ne
génère aucune géométrie à partir de photos.
"""
from sqlalchemy import Column, Integer, String, DateTime, Date, Text, JSON, Numeric, ForeignKey, Index
from sqlalchemy.sql import func

from database import Base

CATEGORIES_EQUIPEMENT = ("electricite", "plomberie", "climatisation", "ascenseur", "securite_incendie",
                         "groupe_electrogene", "pompe_surpresseur", "controle_acces", "videosurveillance",
                         "toiture", "autre")
ETATS_EQUIPEMENT = ("bon", "a_surveiller", "defaillant", "hors_service")
PRIORITES = ("basse", "normale", "haute", "urgente")
STATUTS_INTERVENTION = ("ouverte", "planifiee", "en_cours", "terminee", "annulee")


class Equipement(Base):
    __tablename__ = "equipements"

    id = Column(Integer, primary_key=True)
    batiment_id = Column(Integer, ForeignKey("batiments.id"), nullable=False)
    niveau_id = Column(Integer, ForeignKey("niveaux.id"))
    lot_id = Column(Integer, ForeignKey("lots.id"))
    categorie = Column(String(30), nullable=False)
    nom = Column(String(200), nullable=False)
    marque = Column(String(100))
    modele = Column(String(100))
    numero_serie = Column(String(100))
    date_installation = Column(Date)
    garantie_jusqu_au = Column(Date)
    etat = Column(String(20), nullable=False, default="bon")
    position_3d = Column(JSON)          # {x, y, z} dans le repère du modèle 3D du bâtiment (si fourni)
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_equipements_batiment", "batiment_id"),)


class Intervention(Base):
    """Demande et suivi d'intervention (maintenance) — l'historique d'un équipement ou d'un lot."""
    __tablename__ = "interventions"

    id = Column(Integer, primary_key=True)
    batiment_id = Column(Integer, ForeignKey("batiments.id"))          # facultatif : demande d'un locataire sur un bien seul
    bien_id = Column(Integer, ForeignKey("biens.id"))
    bail_id = Column(Integer, ForeignKey("baux.id"))
    lot_id = Column(Integer, ForeignKey("lots.id"))
    equipement_id = Column(Integer, ForeignKey("equipements.id"))
    titre = Column(String(200), nullable=False)
    description = Column(Text)
    priorite = Column(String(10), nullable=False, default="normale")
    statut = Column(String(20), nullable=False, default="ouverte")
    demandeur_id = Column(Integer, ForeignKey("users.id"))
    assigne_a = Column(Integer, ForeignKey("users.id"))
    prestataire = Column(String(200))
    date_prevue = Column(DateTime(timezone=True))
    date_realisation = Column(DateTime(timezone=True))
    cout = Column(Numeric(14, 2))
    devise = Column(String(3), nullable=False, default="XOF", server_default="XOF")
    rapport = Column(Text)
    etat_equipement_apres = Column(String(20))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (Index("ix_interventions_batiment_statut", "batiment_id", "statut"),
                      Index("ix_interventions_equipement", "equipement_id"),
                      Index("ix_interventions_bien", "bien_id"), Index("ix_interventions_bail", "bail_id"))
