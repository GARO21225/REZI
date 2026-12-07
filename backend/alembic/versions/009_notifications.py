"""Notifications dans l'application

Revision ID: 009_notifications
Revises: 008_metier_reservations
Create Date: 2026-12-07

Ajout uniquement : table notifications.
"""
from alembic import op
import sqlalchemy as sa

revision = "009_notifications"
down_revision = "008_metier_reservations"
branch_labels = None
depends_on = None


def upgrade():
    if "notifications" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("titre", sa.String(), nullable=False),
        sa.Column("texte", sa.Text()),
        sa.Column("action", sa.String()),
        sa.Column("donnees", sa.JSON()),
        sa.Column("lue", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_notifications_user_lue", "notifications", ["user_id", "lue"])


def downgrade():
    op.execute("DROP TABLE IF EXISTS notifications")
