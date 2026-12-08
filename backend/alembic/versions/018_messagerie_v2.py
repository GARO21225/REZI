"""Messagerie v2 : groupes, participants, pièces jointes, messages système

Revision ID: 018_messagerie_v2
Revises: 017_sig
Create Date: 2026-12-08

Ajouts : colonnes type / titre / cree_par sur conversations, type et pièce jointe sur
messages, table participants_conversation remplie depuis les conversations existantes
(user1 / user2, position de lecture déduite des messages déjà lus). Assouplissements sans
perte : conversations.user2_id et messages.sender_id peuvent être vides (groupes, messages
système). Aucune donnée supprimée.
"""
from alembic import op
import sqlalchemy as sa

revision = "018_messagerie_v2"
down_revision = "017_sig"
branch_labels = None
depends_on = None


def _cols(t):
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(t)}


def upgrade():
    c = _cols("conversations")
    if "type" not in c:
        op.add_column("conversations", sa.Column("type", sa.String(20), nullable=False, server_default="directe"))
    if "titre" not in c:
        op.add_column("conversations", sa.Column("titre", sa.String(200)))
    if "cree_par" not in c:
        op.add_column("conversations", sa.Column("cree_par", sa.Integer(), sa.ForeignKey("users.id")))
    op.execute("ALTER TABLE conversations ALTER COLUMN user2_id DROP NOT NULL")
    m = _cols("messages")
    if "type" not in m:
        op.add_column("messages", sa.Column("type", sa.String(10), nullable=False, server_default="texte"))
    for nom, typ in (("fichier_chemin", sa.String()), ("fichier_nom", sa.String(200)), ("fichier_taille", sa.Integer())):
        if nom not in m:
            op.add_column("messages", sa.Column(nom, typ))
    op.execute("ALTER TABLE messages ALTER COLUMN sender_id DROP NOT NULL")
    if "participants_conversation" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "participants_conversation",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("role", sa.String(10), nullable=False),
            sa.Column("dernier_lu_id", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("actif", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.UniqueConstraint("conversation_id", "user_id", name="uq_participant_conversation"),
        )
        op.create_index("ix_participants_conversation_user", "participants_conversation", ["user_id"])
        # Participants des conversations existantes ; lu jusqu'au dernier message déjà lu ou envoyé
        op.execute("""
            INSERT INTO participants_conversation (conversation_id, user_id, role, dernier_lu_id)
            SELECT c.id, u.uid, 'membre',
                   COALESCE((SELECT max(m.id) FROM messages m WHERE m.conversation_id = c.id
                             AND (m.sender_id = u.uid OR m.lu)), 0)
            FROM conversations c
            CROSS JOIN LATERAL (SELECT c.user1_id AS uid UNION SELECT c.user2_id) u
            WHERE u.uid IS NOT NULL
            ON CONFLICT DO NOTHING
        """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS participants_conversation")
