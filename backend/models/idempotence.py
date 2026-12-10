from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func

from database import Base


class CleIdempotence(Base):
    """Créations déjà faites avec une clé « Idempotency-Key » (voir services/idempotence.py)."""
    __tablename__ = "cles_idempotence"

    id = Column(Integer, primary_key=True)
    cle = Column(String(100), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"))
    route = Column(String(60), nullable=False)
    objet_id = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("cle", "user_id", "route", name="uq_cle_idempotence"),)
