from sqlalchemy import Column, Integer, String, Date, DateTime, Numeric, ForeignKey, Index
from sqlalchemy.sql import func
from database import Base

DEVISES = ("XOF", "EUR", "USD")


class TauxChange(Base):
    """Taux de conversion vers le franc CFA (XOF), saisi par un administrateur.
    Sert à l'affichage et à convertir en XOF le paiement Mobile Money d'une annonce en
    EUR / USD. Jamais de conversion silencieuse : le taux appliqué est enregistré sur le paiement."""
    __tablename__ = "taux_change"

    id = Column(Integer, primary_key=True)
    devise = Column(String(3), nullable=False)
    taux_xof = Column(Numeric(18, 6), nullable=False)   # 1 unité de `devise` = taux_xof XOF
    date_effet = Column(Date, nullable=False)
    source = Column(String)
    cree_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_taux_change_devise_date", "devise", "date_effet"),)
