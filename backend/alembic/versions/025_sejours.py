"""Séjours au niveau des plateformes de réservation : tarification, calendrier de l'hôte,
réservation instantanée, conditions d'annulation, synchronisation iCal.

Revision ID: 025_sejours
Revises: 024_effacer_conversation

Additive et rejouable : colonnes nouvelles (valeurs par défaut neutres : aucun frais, 1 nuit minimum,
pas de réduction, réservation sur demande, annulation « modérée ») et une table de dates bloquées.
Aucune donnée existante n'est modifiée.
"""
from alembic import op
import sqlalchemy as sa

revision = "025_sejours"
down_revision = "024_effacer_conversation"
branch_labels = None
depends_on = None

RESIDENCES = [
    ("frais_menage", sa.Numeric(14, 2), "0"),
    ("sejour_min_nuits", sa.Integer(), "1"),
    ("reduction_semaine_pct", sa.Integer(), "0"),
    ("reduction_mois_pct", sa.Integer(), "0"),
    ("reservation_instantanee", sa.Boolean(), "false"),
    ("politique_annulation", sa.String(20), "moderee"),
    ("heure_arrivee", sa.String(5), "14:00"),
    ("heure_depart", sa.String(5), "11:00"),
]


def upgrade():
    insp = sa.inspect(op.get_bind())
    cols = {c["name"] for c in insp.get_columns("residences")}
    for nom, type_, defaut in RESIDENCES:
        if nom not in cols:
            op.add_column("residences", sa.Column(nom, type_, nullable=False, server_default=defaut))
    for nom, type_ in (("regles", sa.Text()), ("ical_import_url", sa.String(500)),
                       ("ical_synchro_le", sa.DateTime(timezone=True)), ("ical_erreur", sa.String(300))):
        if nom not in cols:
            op.add_column("residences", sa.Column(nom, type_, nullable=True))
    cols = {c["name"] for c in insp.get_columns("reservations")}
    if "detail_prix" not in cols:
        op.add_column("reservations", sa.Column("detail_prix", sa.JSON(), nullable=True))
    if "montant_remboursable" not in cols:
        op.add_column("reservations", sa.Column("montant_remboursable", sa.Numeric(14, 2), nullable=True))
    if "indisponibilites_residence" not in insp.get_table_names():
        op.create_table(
            "indisponibilites_residence",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("residence_id", sa.Integer(), sa.ForeignKey("residences.id", ondelete="CASCADE"), nullable=False),
            sa.Column("date_debut", sa.Date(), nullable=False),
            sa.Column("date_fin", sa.Date(), nullable=False),          # exclue (comme une date de départ)
            sa.Column("motif", sa.String(200)),
            sa.Column("source", sa.String(20), nullable=False, server_default="hote"),   # hote | ical
            sa.Column("uid_externe", sa.String(300)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("idx_indispo_residence", "indisponibilites_residence", ["residence_id", "date_debut"])


def downgrade():
    op.drop_index("idx_indispo_residence", table_name="indisponibilites_residence")
    op.drop_table("indisponibilites_residence")
    op.drop_column("reservations", "montant_remboursable")
    op.drop_column("reservations", "detail_prix")
    for nom in ("ical_erreur", "ical_synchro_le", "ical_import_url", "regles"):
        op.drop_column("residences", nom)
    for nom, _, _ in reversed(RESIDENCES):
        op.drop_column("residences", nom)
