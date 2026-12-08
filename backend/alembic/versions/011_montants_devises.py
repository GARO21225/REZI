"""Montants exacts (numeric) et devises

Revision ID: 011_montants_devises
Revises: 010_postgis
Create Date: 2026-12-08

  - Montants en NUMERIC(14,2) au lieu de nombres à virgule flottante (calculs exacts) :
    conversion sans perte pour des prix en FCFA ou avec centimes ;
  - devise (XOF par défaut) sur residences et reservations ;
  - sur paiements : montant et devise d'origine + taux appliqué (paiement toujours en XOF) ;
  - table taux_change, préremplie avec la parité FIXE officielle EUR/XOF (1 € = 655,957 FCFA,
    zone UEMOA). Aucun autre taux n'est inventé : USD doit être saisi par un admin.
"""
from alembic import op
import sqlalchemy as sa

revision = "011_montants_devises"
down_revision = "010_postgis"
branch_labels = None
depends_on = None

MONTANTS = [("residences", "prix_par_nuit"), ("reservations", "prix_total"),
            ("paiements", "montant"), ("paiements", "montant_frais"), ("paiements", "montant_total")]


def _colonnes(table):
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade():
    for table, col in MONTANTS:
        op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{col}" TYPE NUMERIC(14,2) USING round("{col}"::numeric, 2)')
    if "devise" not in _colonnes("residences"):
        op.add_column("residences", sa.Column("devise", sa.String(3), nullable=False, server_default="XOF"))
    if "devise" not in _colonnes("reservations"):
        op.add_column("reservations", sa.Column("devise", sa.String(3), nullable=False, server_default="XOF"))
    cols = _colonnes("paiements")
    if "montant_origine" not in cols:
        op.add_column("paiements", sa.Column("montant_origine", sa.Numeric(14, 2)))
    if "devise_origine" not in cols:
        op.add_column("paiements", sa.Column("devise_origine", sa.String(3)))
    if "taux_change" not in cols:
        op.add_column("paiements", sa.Column("taux_change", sa.Numeric(18, 6)))
    if "taux_change" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "taux_change",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("devise", sa.String(3), nullable=False),
            sa.Column("taux_xof", sa.Numeric(18, 6), nullable=False),
            sa.Column("date_effet", sa.Date(), nullable=False),
            sa.Column("source", sa.String()),
            sa.Column("cree_par", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_taux_change_devise_date", "taux_change", ["devise", "date_effet"])
        op.execute("INSERT INTO taux_change (devise, taux_xof, date_effet, source) VALUES "
                   "('EUR', 655.957, DATE '1999-01-01', 'Parité fixe officielle EUR/XOF (BCEAO)')")


def downgrade():
    op.execute("DROP TABLE IF EXISTS taux_change")
    for col in ("montant_origine", "devise_origine", "taux_change"):
        op.execute(f'ALTER TABLE paiements DROP COLUMN IF EXISTS "{col}"')
    # Les montants restent en NUMERIC (aucune perte) ; la devise est conservée.
