from sqlalchemy import Column, Integer, String, DateTime, JSON, Index
from sqlalchemy.sql import func
from database import Base


class CodeVerification(Base):
    """Code à usage unique envoyé par email (inscription, réinitialisation du mot de passe).

    Le code n'est jamais stocké en clair (empreinte HMAC) ; pour l'inscription, `donnees`
    contient le mot de passe déjà haché (bcrypt), jamais le mot de passe en clair.
    """
    __tablename__ = "codes_verification"

    id = Column(Integer, primary_key=True)
    email = Column(String, nullable=False)
    objet = Column(String, nullable=False)  # inscription | reinitialisation
    code_hash = Column(String, nullable=False)
    donnees = Column(JSON)
    essais = Column(Integer, nullable=False, default=0)
    expire_le = Column(DateTime(timezone=True), nullable=False)
    utilise_le = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_codes_verification_email_objet", "email", "objet"),)
