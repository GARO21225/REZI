from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON, Index
from sqlalchemy.sql import func
from database import Base


class Notification(Base):
    """Notification dans l'application (cloche), créée par un événement métier réel."""
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    type = Column(String, nullable=False)          # nouvelle_reservation, reservation_confirmee…
    titre = Column(String, nullable=False)
    texte = Column(Text)
    action = Column(String)                         # reservation | residence | message | paiement | compte
    donnees = Column(JSON)                          # identifiants utiles (reservation_id, residence_id…)
    lue = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_notifications_user_lue", "user_id", "lue"),)
