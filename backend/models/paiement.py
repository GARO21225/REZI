from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, Boolean, Numeric
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import enum


class OperateurMobile(str, enum.Enum):
    orange_money = "orange_money"
    mtn_momo = "mtn_momo"
    wave = "wave"
    moov_money = "moov_money"
    # Agrégateurs : la personne choisit son moyen (Orange, MTN, Moov, Wave, carte) sur leur page sécurisée
    cinetpay = "cinetpay"
    paydunya = "paydunya"


class StatutPaiement(str, enum.Enum):
    en_attente = "en_attente"
    initie = "initie"
    confirme = "confirme"
    echoue = "echoue"
    rembourse = "rembourse"


# Statuts définitifs : un webhook ou une vérification ne peut plus les modifier.
STATUTS_FINAUX = {StatutPaiement.confirme.value, StatutPaiement.echoue.value, StatutPaiement.rembourse.value}


class Paiement(Base):
    __tablename__ = "paiements"

    id = Column(Integer, primary_key=True, index=True)
    reservation_id = Column(Integer, ForeignKey("reservations.id"), nullable=False)
    usager_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # Montants exacts. Le paiement Mobile Money est toujours en XOF ; pour une annonce en
    # EUR / USD, le montant d'origine et le taux appliqué sont conservés.
    montant = Column(Numeric(14, 2), nullable=False)
    montant_frais = Column(Numeric(14, 2), default=0)
    montant_total = Column(Numeric(14, 2), nullable=False)
    devise = Column(String, default="XOF")
    montant_origine = Column(Numeric(14, 2))
    devise_origine = Column(String(3))
    taux_change = Column(Numeric(18, 6))

    # Mobile Money — valeurs de OperateurMobile / StatutPaiement, stockées en texte
    operateur = Column(String, nullable=False)
    numero_telephone = Column(String, nullable=False)
    reference_externe = Column(String, unique=True)  # identifiant renvoyé par l'opérateur
    reference_interne = Column(String, unique=True)  # notre référence

    statut = Column(String, default=StatutPaiement.en_attente.value)
    message_statut = Column(Text)
    # Paiement fictif (PAYMENT_MODE=simulation) : jamais d'argent réel.
    simule = Column(Boolean, default=False)
    # Jeton secret remis par l'opérateur à l'initiation et renvoyé dans sa notification (Orange).
    jeton_notification = Column(String)

    callback_url = Column(String)
    callback_recu = Column(String)  # JSON brut du dernier callback

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    confirmed_at = Column(DateTime(timezone=True))

    reservation = relationship("Reservation", backref="paiements")
    usager = relationship("User", backref="paiements")
