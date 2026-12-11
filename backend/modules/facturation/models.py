"""
Factures d'honoraires de l'agence (commission de vente, frais de gestion locative, honoraires de visite…).

Numéro FA-AAAA-NNNNNN attribué UNE fois, à l'émission (séquence : jamais réutilisé) ; une facture émise ne se
modifie plus et ne s'efface jamais : elle se règle ou s'annule (motif conservé).
"""
from sqlalchemy import JSON, Column, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func

from database import Base

STATUTS_FACTURE = ("brouillon", "emise", "payee", "annulee")


class Facture(Base):
    __tablename__ = "factures"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"), nullable=False)
    numero = Column(String(30), unique=True)                     # attribué à l'émission
    client_id = Column(Integer, ForeignKey("crm_clients.id"))
    client_nom = Column(String(200), nullable=False)
    client_adresse = Column(Text)
    objet = Column(String(300), nullable=False)
    lignes = Column(JSON, nullable=False)                         # [{libelle, quantite, prix_unitaire}]
    montant_ht = Column(Numeric(14, 2), nullable=False)
    tva_pct = Column(Numeric(5, 2), nullable=False, default=18)
    montant_tva = Column(Numeric(14, 2), nullable=False)
    montant_ttc = Column(Numeric(14, 2), nullable=False)
    devise = Column(String(3), nullable=False, default="XOF")
    transaction_id = Column(Integer, ForeignKey("transactions.id"))
    bail_id = Column(Integer, ForeignKey("baux.id"))
    statut = Column(String(12), nullable=False, default="brouillon")
    date_emission = Column(Date)
    date_echeance = Column(Date)
    payee_le = Column(Date)
    mode_paiement = Column(String(20))
    motif_annulation = Column(String(300))
    notes = Column(Text)
    cree_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (Index("ix_factures_organisation_statut", "organisation_id", "statut"),)
