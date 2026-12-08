"""Journal d'audit

Revision ID: 012_journal_audit
Revises: 011_montants_devises
Create Date: 2026-12-08

Ajout uniquement : table journal_audit.
"""
from alembic import op
import sqlalchemy as sa

revision = "012_journal_audit"
down_revision = "011_montants_devises"
branch_labels = None
depends_on = None


def upgrade():
    if "journal_audit" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "journal_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("acteur_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("objet_type", sa.String()),
        sa.Column("objet_id", sa.Integer()),
        sa.Column("details", sa.JSON()),
        sa.Column("ip", sa.String()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_journal_audit_objet", "journal_audit", ["objet_type", "objet_id"])
    op.create_index("ix_journal_audit_acteur", "journal_audit", ["acteur_id"])
    op.create_index("ix_journal_audit_date", "journal_audit", ["created_at"])


def downgrade():
    op.execute("DROP TABLE IF EXISTS journal_audit")
