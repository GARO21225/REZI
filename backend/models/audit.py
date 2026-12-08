from sqlalchemy import Column, Integer, String, DateTime, JSON, ForeignKey, Index
from sqlalchemy.sql import func
from database import Base


class JournalAudit(Base):
    """Trace des actions sensibles (qui, quoi, sur quel objet, quand, d'où). Jamais modifiée."""
    __tablename__ = "journal_audit"

    id = Column(Integer, primary_key=True)
    acteur_id = Column(Integer, ForeignKey("users.id"))   # vide = système / opérateur de paiement
    action = Column(String, nullable=False)               # ex. paiement.confirme, utilisateur.role
    objet_type = Column(String)
    objet_id = Column(Integer)
    details = Column(JSON)
    ip = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        Index("ix_journal_audit_objet", "objet_type", "objet_id"),
        Index("ix_journal_audit_acteur", "acteur_id"),
        Index("ix_journal_audit_date", "created_at"),
    )
