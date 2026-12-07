"""Limitation de débit et révocation des sessions

Revision ID: 007_securite_sessions
Revises: 006_reconciliation
Create Date: 2026-12-07

Ajouts uniquement : colonne users.token_version (0 pour tous les comptes existants : les
sessions en cours restent valides) et table tentatives_acces.
"""
from alembic import op
import sqlalchemy as sa

revision = "007_securite_sessions"
down_revision = "006_reconciliation"
branch_labels = None
depends_on = None


def upgrade():
    insp = sa.inspect(op.get_bind())
    if "token_version" not in {c["name"] for c in insp.get_columns("users")}:
        op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
    if "tentatives_acces" not in insp.get_table_names():
        op.create_table(
            "tentatives_acces",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("cle", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_tentatives_acces_cle_date", "tentatives_acces", ["cle", "created_at"])


def downgrade():
    op.execute("DROP TABLE IF EXISTS tentatives_acces")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS token_version")
