"""Clés d'idempotence : un même formulaire envoyé deux fois ne crée qu'un objet

Revision ID: 021_idempotence
Revises: 020_visite_multi_pieces

Additive et rejouable : une table nouvelle, aucune donnée modifiée.
"""
from alembic import op
import sqlalchemy as sa

revision = "021_idempotence"
down_revision = "020_visite_multi_pieces"
branch_labels = None
depends_on = None


def upgrade():
    if "cles_idempotence" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "cles_idempotence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cle", sa.String(100), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("route", sa.String(60), nullable=False),
        sa.Column("objet_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("cle", "user_id", "route", name="uq_cle_idempotence"),
    )


def downgrade():
    op.drop_table("cles_idempotence")
