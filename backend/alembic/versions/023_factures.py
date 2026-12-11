"""Factures d'honoraires des agences

Revision ID: 023_factures
Revises: 022_interventions_locataire

Additive et rejouable : une table nouvelle et une séquence de numérotation ; aucune donnée modifiée.
"""
from alembic import op
import sqlalchemy as sa

revision = "023_factures"
down_revision = "022_interventions_locataire"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SEQUENCE IF NOT EXISTS factures_numero_seq")
    if "factures" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "factures",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("numero", sa.String(30), unique=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("crm_clients.id")),
        sa.Column("client_nom", sa.String(200), nullable=False),
        sa.Column("client_adresse", sa.Text()),
        sa.Column("objet", sa.String(300), nullable=False),
        sa.Column("lignes", sa.JSON(), nullable=False),
        sa.Column("montant_ht", sa.Numeric(14, 2), nullable=False),
        sa.Column("tva_pct", sa.Numeric(5, 2), nullable=False, server_default="18"),
        sa.Column("montant_tva", sa.Numeric(14, 2), nullable=False),
        sa.Column("montant_ttc", sa.Numeric(14, 2), nullable=False),
        sa.Column("devise", sa.String(3), nullable=False, server_default="XOF"),
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("transactions.id")),
        sa.Column("bail_id", sa.Integer(), sa.ForeignKey("baux.id")),
        sa.Column("statut", sa.String(12), nullable=False, server_default="brouillon"),
        sa.Column("date_emission", sa.Date()),
        sa.Column("date_echeance", sa.Date()),
        sa.Column("payee_le", sa.Date()),
        sa.Column("mode_paiement", sa.String(20)),
        sa.Column("motif_annulation", sa.String(300)),
        sa.Column("notes", sa.Text()),
        sa.Column("cree_par", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_factures_organisation_statut", "factures", ["organisation_id", "statut"])


def downgrade():
    pass   # non destructif : une facture émise est une pièce comptable, elle n'est jamais effacée
