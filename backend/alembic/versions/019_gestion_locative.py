"""Gestion locative (baux, échéances, encaissements) et rappel des relances CRM

Revision ID: 019_gestion_locative
Revises: 018_messagerie_v2
Create Date: 2026-12-08

Règles du projet : migrations ADDITIVES et IDEMPOTENTES. Ici : trois tables nouvelles,
deux séquences de numérotation et une colonne facultative sur crm_relances. Aucune donnée
existante n'est modifiée.
"""
from alembic import op
import sqlalchemy as sa


revision = '019_gestion_locative'
down_revision = '018_messagerie_v2'
branch_labels = None
depends_on = None


def upgrade():
    insp = sa.inspect(op.get_bind())
    tables = insp.get_table_names()
    op.execute("CREATE SEQUENCE IF NOT EXISTS baux_reference_seq")
    op.execute("CREATE SEQUENCE IF NOT EXISTS quittances_numero_seq")

    if "crm_relances" in tables and "rappel_envoye_le" not in {c["name"] for c in insp.get_columns("crm_relances")}:
        op.add_column("crm_relances", sa.Column("rappel_envoye_le", sa.DateTime(timezone=True), nullable=True))

    if "baux" not in tables:
        op.create_table(
            "baux",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("reference", sa.String(30), unique=True),
            sa.Column("bien_id", sa.Integer(), sa.ForeignKey("biens.id"), nullable=False),
            sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id")),
            sa.Column("bailleur_user_id", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("bailleur_nom", sa.String(200), nullable=False),
            sa.Column("locataire_user_id", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("locataire_nom", sa.String(200), nullable=False),
            sa.Column("locataire_telephone", sa.String(40)),
            sa.Column("locataire_email", sa.String(200)),
            sa.Column("loyer_mensuel", sa.Numeric(14, 2), nullable=False),
            sa.Column("charges_mensuelles", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("devise", sa.String(3), nullable=False, server_default="XOF"),
            sa.Column("depot_garantie", sa.Numeric(14, 2)),
            sa.Column("date_debut", sa.Date(), nullable=False),
            sa.Column("date_fin", sa.Date()),
            sa.Column("jour_echeance", sa.Integer(), nullable=False, server_default="5"),
            sa.Column("statut", sa.String(20), nullable=False, server_default="actif"),
            sa.Column("motif_resiliation", sa.String(300)),
            sa.Column("notes", sa.Text()),
            sa.Column("cree_par", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        )
        op.create_index("ix_baux_bien", "baux", ["bien_id"])
        op.create_index("ix_baux_organisation", "baux", ["organisation_id"])
        op.create_index("ix_baux_locataire", "baux", ["locataire_user_id"])

    if "echeances_loyer" not in tables:
        op.create_table(
            "echeances_loyer",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("bail_id", sa.Integer(), sa.ForeignKey("baux.id"), nullable=False),
            sa.Column("periode", sa.Date(), nullable=False),
            sa.Column("debut", sa.Date(), nullable=False),
            sa.Column("fin", sa.Date(), nullable=False),
            sa.Column("date_limite", sa.Date(), nullable=False),
            sa.Column("loyer", sa.Numeric(14, 2), nullable=False),
            sa.Column("charges", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("montant_paye", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("quittance_numero", sa.String(30), unique=True),
            sa.Column("quittance_le", sa.DateTime(timezone=True)),
            sa.Column("retard_signale_le", sa.DateTime(timezone=True)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
            sa.UniqueConstraint("bail_id", "periode", name="uq_echeance_bail_periode"),
        )
        op.create_index("ix_echeances_limite", "echeances_loyer", ["date_limite"])

    if "encaissements_loyer" not in tables:
        op.create_table(
            "encaissements_loyer",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("bail_id", sa.Integer(), sa.ForeignKey("baux.id"), nullable=False),
            sa.Column("echeance_id", sa.Integer(), sa.ForeignKey("echeances_loyer.id"), nullable=False),
            sa.Column("montant", sa.Numeric(14, 2), nullable=False),
            sa.Column("date_paiement", sa.Date(), nullable=False),
            sa.Column("mode", sa.String(20), nullable=False),
            sa.Column("reference", sa.String(100)),
            sa.Column("enregistre_par", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        )
        op.create_index("ix_encaissements_echeance", "encaissements_loyer", ["echeance_id"])


def downgrade():
    # Retour arrière explicite seulement (efface les baux saisis) : à ne lancer qu'après sauvegarde.
    op.drop_table("encaissements_loyer")
    op.drop_table("echeances_loyer")
    op.drop_table("baux")
    op.drop_column("crm_relances", "rappel_envoye_le")
    op.execute("DROP SEQUENCE IF EXISTS quittances_numero_seq")
    op.execute("DROP SEQUENCE IF EXISTS baux_reference_seq")
