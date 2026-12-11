from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, Index, UniqueConstraint
from sqlalchemy.sql import func
from database import Base

TYPES_CONVERSATION = ("directe", "groupe")


class Conversation(Base):
    __tablename__ = "conversations"
    id = Column(Integer, primary_key=True, index=True)
    type = Column(String(20), nullable=False, default="directe", server_default="directe")
    titre = Column(String(200))                      # conversations de groupe
    cree_par = Column(Integer, ForeignKey("users.id"))
    # Conversations directes (compatibilité) ; les participants font foi : table participants_conversation
    user1_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    user2_id = Column(Integer, ForeignKey("users.id"))
    residence_titre = Column(String)
    dernier_message = Column(Text)
    derniere_activite = Column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ParticipantConversation(Base):
    __tablename__ = "participants_conversation"
    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    role = Column(String(10), nullable=False, default="membre")        # membre | admin
    dernier_lu_id = Column(Integer, nullable=False, default=0, server_default="0")
    efface_jusqu_a_id = Column(Integer, nullable=False, default=0, server_default="0")   # « supprimer pour moi »
    actif = Column(Boolean, nullable=False, default=True, server_default="true")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("conversation_id", "user_id", name="uq_participant_conversation"),
                      Index("ix_participants_conversation_user", "user_id"))


class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id"))           # vide = message système
    contenu = Column(Text, nullable=False)
    type = Column(String(10), nullable=False, default="texte", server_default="texte")   # texte | fichier | systeme
    fichier_chemin = Column(String)                                # pièce jointe PRIVÉE (uploads/prive)
    fichier_nom = Column(String(200))
    fichier_taille = Column(Integer)
    lu = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_messages_conv", "conversation_id"),
        Index("ix_messages_sender", "sender_id"),
    )
