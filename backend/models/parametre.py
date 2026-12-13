from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func

from database import Base


class Parametre(Base):
    """Réglage modifiable par un administrateur (Administration → Paramètres).
    Prioritaire sur le fichier .env du serveur ; une valeur secrète est stockée CHIFFRÉE (services/parametres.py)."""
    __tablename__ = "parametres"

    cle = Column(String(60), primary_key=True)
    valeur = Column(Text, nullable=False, default="")
    modifie_le = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    modifie_par = Column(Integer, ForeignKey("users.id"))
