from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, UniqueConstraint, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base

TYPES_ORGANISATION = ("agence", "promoteur", "syndic", "gestionnaire", "independant", "notaire",
                      "geometre", "expert", "banque")
ROLES_MEMBRE = ("responsable", "administrateur", "agent", "lecteur")


class Organisation(Base):
    """Agence immobilière, promoteur, cabinet de notaire, banque… (multi-organisation)."""
    __tablename__ = "organisations"

    id = Column(Integer, primary_key=True)
    nom = Column(String(200), nullable=False)
    type = Column(String(30), nullable=False, default="agence")
    rccm = Column(String(60))               # registre du commerce
    email = Column(String(200))
    telephone = Column(String(40))
    adresse = Column(String(300))
    ville = Column(String(100))
    logo_url = Column(String)
    actif = Column(Boolean, nullable=False, default=True, server_default="true")
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    membres = relationship("MembreOrganisation", back_populates="organisation", cascade="all, delete-orphan")


class MembreOrganisation(Base):
    """Un compte dans une organisation. « Agent » = membre de rôle agent."""
    __tablename__ = "membres_organisation"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    role = Column(String(20), nullable=False, default="agent")
    actif = Column(Boolean, nullable=False, default=True, server_default="true")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    organisation = relationship("Organisation", back_populates="membres")
    user = relationship("User")

    __table_args__ = (
        UniqueConstraint("organisation_id", "user_id", name="uq_membre_organisation"),
        Index("ix_membres_organisation_user", "user_id"),
    )
