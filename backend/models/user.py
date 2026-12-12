from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Index, JSON
from sqlalchemy.sql import func
from database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    nom = Column(String, nullable=False)
    prenom = Column(String, nullable=False)
    telephone = Column(String)
    hashed_password = Column(String, nullable=False)
    role = Column(String, default="usager")   # usager | proprietaire | admin
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    carte_identite_url = Column(String)
    justificatif_domicile_url = Column(String)
    documents_verified = Column(Boolean, default=False)
    # Vérification des pièces (migration 026) : aucune | a_verifier | verifiee | refusee
    pieces_statut = Column(String(20), nullable=False, default="aucune", server_default="aucune")
    pieces_motif = Column(String(300))                 # motif d'un refus, montré à la personne
    pieces_envoyees_le = Column(DateTime(timezone=True))
    fcm_token = Column(String)
    fcm_platform = Column(String, default="web")
    # Incrémenté à chaque changement / réinitialisation du mot de passe ou « déconnecter
    # tous mes appareils » : les jetons portant une version plus ancienne sont refusés.
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Favori(Base):
    __tablename__ = "favoris"
    id           = Column(Integer, primary_key=True)
    user_id      = Column(Integer, ForeignKey("users.id"), nullable=False)
    residence_id = Column(Integer, ForeignKey("residences.id"), nullable=False)
    created_at   = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_favoris_user", "user_id"),)


class DemandeProprietaire(Base):
    """Demande d'un usager pour devenir propriétaire, validée ou refusée par un admin."""
    __tablename__ = "demandes_proprietaire"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    donnees = Column(JSON)                      # type de bien, ville, WhatsApp, nombre de logements…
    statut = Column(String, nullable=False, default="en_attente")  # en_attente | validee | refusee
    traitee_par = Column(Integer, ForeignKey("users.id"))
    traitee_le = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
