"""Colonne residences.updated_at (migration écrite directement sur le serveur de production)

Revision ID: 006_residences_updated_at
Revises: 005_avis

Cette migration a été créée et appliquée sur le VPS sans être versionnée : la base de
production porte donc le numéro « 006_residences_updated_at ». Elle est reprise ici À
L'IDENTIQUE (même identifiant) pour que l'historique Alembic du dépôt connaisse cet état ;
006_reconciliation la suit. Idempotente : sans effet si la colonne existe déjà.
"""
from alembic import op
import sqlalchemy as sa

revision = "006_residences_updated_at"
down_revision = "005_avis"
branch_labels = None
depends_on = None


def upgrade():
    colonnes = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("residences")}
    if "updated_at" not in colonnes:
        op.add_column("residences", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("residences", "updated_at")
