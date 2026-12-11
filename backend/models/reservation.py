from sqlalchemy import Column, Integer, String, Float, Numeric, Date, DateTime, Text, ForeignKey, Boolean, JSON, Index, text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base

# Statuts possibles d'une réservation (chaînes stockées en base).
class StatutReservation:
    en_attente = "en_attente"
    confirmee = "confirmee"
    refusee = "refusee"
    annulee = "annulee"
    terminee = "terminee"


class Reservation(Base):
    __tablename__ = "reservations"
    id = Column(Integer, primary_key=True, index=True)
    usager_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    residence_id = Column(Integer, ForeignKey("residences.id"), nullable=False)
    date_debut = Column(DateTime, nullable=False)
    date_fin = Column(DateTime, nullable=False)
    nb_personnes = Column(Integer, default=1)
    prix_total = Column(Numeric(14, 2), nullable=False)
    devise = Column(String(3), nullable=False, default="XOF", server_default="XOF")
    statut = Column(String, default="en_attente")
    message = Column(Text)
    note = Column(Integer)
    commentaire = Column(Text)
    detail_prix = Column(JSON)                         # devis figé à la réservation (nuits, réductions, ménage)
    montant_remboursable = Column(Numeric(14, 2))      # calculé à l'annulation selon les conditions
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Avis(Base):
    __tablename__ = "avis"
    id           = Column(Integer, primary_key=True)
    residence_id = Column(Integer, ForeignKey("residences.id"), nullable=False)
    user_id      = Column(Integer, ForeignKey("users.id"), nullable=False)
    reservation_id = Column(Integer, ForeignKey("reservations.id"), nullable=True)
    note         = Column(Float, nullable=False)
    texte        = Column(Text)
    sous_notes   = Column(JSON)
    reponse      = Column(JSON)     # {auteur, texte}
    verifie      = Column(Boolean, default=False)
    publie       = Column(Boolean, default=True)
    created_at   = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User")

    __table_args__ = (
        Index("ix_avis_residence", "residence_id"),
        Index("ix_avis_user", "user_id"),
        # Un seul avis par séjour
        Index("ux_avis_reservation", "reservation_id", unique=True,
              postgresql_where=text("reservation_id IS NOT NULL")),
    )


class Indisponibilite(Base):
    """Dates bloquées par l'hôte, ou importées du calendrier d'une autre plateforme (iCal)."""
    __tablename__ = "indisponibilites_residence"
    id = Column(Integer, primary_key=True)
    residence_id = Column(Integer, ForeignKey("residences.id", ondelete="CASCADE"), nullable=False)
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=False)          # exclue
    motif = Column(String(200))
    source = Column(String(20), nullable=False, default="hote", server_default="hote")
    uid_externe = Column(String(300))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("idx_indispo_residence", "residence_id", "date_debut"),)
