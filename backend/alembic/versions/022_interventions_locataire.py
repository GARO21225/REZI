"""Demandes d'intervention du locataire : une intervention peut être rattachée à un bail / un bien

Revision ID: 022_interventions_locataire
Revises: 021_idempotence

Additive et rejouable : deux colonnes facultatives (bien_id, bail_id) ; batiment_id devient facultatif
(un bien loué n'est pas toujours rattaché à un bâtiment). Aucune donnée modifiée ni supprimée.
"""
from alembic import op
import sqlalchemy as sa

revision = "022_interventions_locataire"
down_revision = "021_idempotence"
branch_labels = None
depends_on = None


def upgrade():
    colonnes = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("interventions")}
    if "bien_id" not in colonnes:
        op.add_column("interventions", sa.Column("bien_id", sa.Integer(), sa.ForeignKey("biens.id"), nullable=True))
        op.create_index("ix_interventions_bien", "interventions", ["bien_id"])
    if "bail_id" not in colonnes:
        op.add_column("interventions", sa.Column("bail_id", sa.Integer(), sa.ForeignKey("baux.id"), nullable=True))
        op.create_index("ix_interventions_bail", "interventions", ["bail_id"])
    op.alter_column("interventions", "batiment_id", existing_type=sa.Integer(), nullable=True)


def downgrade():
    # Non destructif : on ne remet pas la contrainte NOT NULL (des demandes sans bâtiment peuvent exister)
    pass
