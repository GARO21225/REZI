"""Paramètres modifiables depuis l'administration (clés e-mail, paiement…), prioritaires sur .env

Revision ID: 027_parametres
Revises: 026_pieces_identite

Additive : une nouvelle table, vide. Rien n'est modifié ailleurs ; sans ligne, REZI garde les valeurs de .env.
"""
from alembic import op
import sqlalchemy as sa

revision = "027_parametres"
down_revision = "026_pieces_identite"
branch_labels = None
depends_on = None


def upgrade():
    if "parametres" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "parametres",
        sa.Column("cle", sa.String(60), primary_key=True),
        sa.Column("valeur", sa.Text(), nullable=False, server_default=""),
        sa.Column("modifie_le", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("modifie_par", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
    )


def downgrade():
    op.drop_table("parametres")
