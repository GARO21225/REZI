"""
Gestion locative.

Un bail lie un bien (module biens) à un locataire. Chaque mois produit une échéance
(loyer + charges) ; les encaissements enregistrés par le gestionnaire la soldent ; une
échéance soldée donne une quittance numérotée. REZI ne prélève rien : les paiements sont
ceux effectivement reçus (espèces, virement, Mobile Money, chèque) et saisis par le
bailleur ou son mandataire. Aucune ligne financière n'est supprimée.
"""
from sqlalchemy import (Column, Integer, String, Date, DateTime, Text, Numeric, ForeignKey, Index,
                        UniqueConstraint)
from sqlalchemy.sql import func

from database import Base

STATUTS_BAIL = ("actif", "resilie", "termine")
MODES_PAIEMENT = ("especes", "virement", "mobile_money", "cheque", "autre")


class Bail(Base):
    __tablename__ = "baux"

    id = Column(Integer, primary_key=True)
    reference = Column(String(30), unique=True)                    # BL-2026-000001
    bien_id = Column(Integer, ForeignKey("biens.id"), nullable=False)
    organisation_id = Column(Integer, ForeignKey("organisations.id"))   # gestionnaire (agence sous mandat)
    bailleur_user_id = Column(Integer, ForeignKey("users.id"))
    bailleur_nom = Column(String(200), nullable=False)             # tel qu'il apparaît sur la quittance
    locataire_user_id = Column(Integer, ForeignKey("users.id"))    # si le locataire a un compte REZI
    locataire_nom = Column(String(200), nullable=False)
    locataire_telephone = Column(String(40))
    locataire_email = Column(String(200))
    loyer_mensuel = Column(Numeric(14, 2), nullable=False)
    charges_mensuelles = Column(Numeric(14, 2), nullable=False, default=0, server_default="0")
    devise = Column(String(3), nullable=False, default="XOF", server_default="XOF")
    depot_garantie = Column(Numeric(14, 2))
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date)                                        # vide : durée indéterminée
    jour_echeance = Column(Integer, nullable=False, default=5, server_default="5")   # date limite dans le mois
    statut = Column(String(20), nullable=False, default="actif", server_default="actif")
    motif_resiliation = Column(String(300))
    notes = Column(Text)
    cree_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_baux_bien", "bien_id"), Index("ix_baux_organisation", "organisation_id"),
                      Index("ix_baux_locataire", "locataire_user_id"))


class Echeance(Base):
    __tablename__ = "echeances_loyer"

    id = Column(Integer, primary_key=True)
    bail_id = Column(Integer, ForeignKey("baux.id"), nullable=False)
    periode = Column(Date, nullable=False)                         # 1er jour du mois concerné
    debut = Column(Date, nullable=False)                           # période réellement couverte (prorata)
    fin = Column(Date, nullable=False)
    date_limite = Column(Date, nullable=False)
    loyer = Column(Numeric(14, 2), nullable=False)
    charges = Column(Numeric(14, 2), nullable=False, default=0, server_default="0")
    montant_paye = Column(Numeric(14, 2), nullable=False, default=0, server_default="0")
    quittance_numero = Column(String(30), unique=True)             # QT-2026-000001, attribué une fois soldée
    quittance_le = Column(DateTime(timezone=True))
    retard_signale_le = Column(DateTime(timezone=True))            # rappel de retard envoyé (une seule fois)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("bail_id", "periode", name="uq_echeance_bail_periode"),
                      Index("ix_echeances_limite", "date_limite"))


class Encaissement(Base):
    __tablename__ = "encaissements_loyer"

    id = Column(Integer, primary_key=True)
    bail_id = Column(Integer, ForeignKey("baux.id"), nullable=False)
    echeance_id = Column(Integer, ForeignKey("echeances_loyer.id"), nullable=False)
    montant = Column(Numeric(14, 2), nullable=False)
    date_paiement = Column(Date, nullable=False)
    mode = Column(String(20), nullable=False)
    reference = Column(String(100))                                # n° de transaction, de chèque…
    enregistre_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_encaissements_echeance", "echeance_id"),)
