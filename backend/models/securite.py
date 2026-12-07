from sqlalchemy import Column, Integer, String, DateTime, Index
from sqlalchemy.sql import func
from database import Base


class TentativeAcces(Base):
    """Trace d'une action limitée (connexion échouée, demande de code…), pour la limitation
    de débit. Partagée entre tous les processus du serveur (stockée en base)."""
    __tablename__ = "tentatives_acces"

    id = Column(Integer, primary_key=True)
    cle = Column(String, nullable=False)  # ex. « login-email:awa@x.ci », « otp-ip:1.2.3.4 »
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (Index("ix_tentatives_acces_cle_date", "cle", "created_at"),)
