"""Visite 360° à plusieurs pièces : passages entre panoramas (medias_bien.liens)

Revision ID: 020_visite_multi_pieces
Revises: 019_gestion_locative

Additive et rejouable : une colonne JSON facultative, aucune donnée modifiée.
"""
from alembic import op
import sqlalchemy as sa

revision = "020_visite_multi_pieces"
down_revision = "019_gestion_locative"
branch_labels = None
depends_on = None


def upgrade():
    if "liens" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("medias_bien")}:
        op.add_column("medias_bien", sa.Column("liens", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("medias_bien", "liens")
