"""« Supprimer une conversation » pour soi (comme les messageries grand public)

Revision ID: 024_effacer_conversation
Revises: 023_factures

Additive : une colonne entière par participant (id du dernier message effacé pour lui, 0 = rien).
Aucun message n'est effacé en base : l'autre participant garde son historique.
"""
from alembic import op
import sqlalchemy as sa

revision = "024_effacer_conversation"
down_revision = "023_factures"
branch_labels = None
depends_on = None


def upgrade():
    colonnes = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("participants_conversation")}
    if "efface_jusqu_a_id" not in colonnes:
        op.add_column("participants_conversation",
                      sa.Column("efface_jusqu_a_id", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    op.drop_column("participants_conversation", "efface_jusqu_a_id")
