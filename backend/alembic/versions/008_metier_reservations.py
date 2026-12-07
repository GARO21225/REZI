"""Archivage des résidences, demandes « devenir propriétaire », avis unifiés

Revision ID: 008_metier_reservations
Revises: 007_securite_sessions
Create Date: 2026-12-07

Ajouts uniquement :
  - residences.archived_at (une résidence avec historique est archivée, plus supprimée) ;
  - table demandes_proprietaire ;
  - les notes laissées sur les réservations (ancien système d'avis) sont COPIÉES dans la
    table `avis` (les colonnes d'origine restent intactes), puis la note moyenne et le
    nombre d'avis de chaque résidence sont recalculés à partir de `avis` ;
  - index unique « un avis par séjour », posé seulement s'il n'existe aucun doublon.
"""
import logging

from alembic import op
import sqlalchemy as sa

revision = "008_metier_reservations"
down_revision = "007_securite_sessions"
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")


def upgrade():
    conn = op.get_bind()
    insp = sa.inspect(conn)
    if "archived_at" not in {c["name"] for c in insp.get_columns("residences")}:
        op.add_column("residences", sa.Column("archived_at", sa.DateTime(timezone=True)))

    if "demandes_proprietaire" not in insp.get_table_names():
        op.create_table(
            "demandes_proprietaire",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("donnees", sa.JSON()),
            sa.Column("statut", sa.String(), nullable=False, server_default="en_attente"),
            sa.Column("traitee_par", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("traitee_le", sa.DateTime(timezone=True)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_demandes_proprietaire_user_id", "demandes_proprietaire", ["user_id"])

    # Copie des anciens avis (reservations.note / commentaire) dans la table avis
    op.execute("""
        INSERT INTO avis (residence_id, user_id, reservation_id, note, texte, verifie, publie, created_at)
        SELECT r.residence_id, r.usager_id, r.id, r.note, r.commentaire, r.statut = 'terminee', true,
               COALESCE(r.updated_at, r.created_at, now())
        FROM reservations r
        WHERE r.note IS NOT NULL AND r.residence_id IS NOT NULL AND r.usager_id IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM avis a WHERE a.reservation_id = r.id)
    """)
    op.execute("""
        UPDATE residences s SET
          nb_avis = COALESCE((SELECT count(*) FROM avis a WHERE a.residence_id = s.id AND a.publie), 0),
          note_moyenne = COALESCE((SELECT round(avg(a.note)::numeric, 2) FROM avis a
                                   WHERE a.residence_id = s.id AND a.publie), 0)
    """)

    doublons = conn.execute(sa.text(
        "SELECT count(*) FROM (SELECT reservation_id FROM avis WHERE reservation_id IS NOT NULL "
        "GROUP BY reservation_id HAVING count(*) > 1) d")).scalar()
    existe = conn.execute(sa.text("SELECT 1 FROM pg_indexes WHERE indexname='ux_avis_reservation'")).scalar()
    if doublons:
        log.warning("008 : index « un avis par séjour » non posé (%s séjour(s) avec plusieurs avis)", doublons)
    elif not existe:
        op.execute("CREATE UNIQUE INDEX ux_avis_reservation ON avis (reservation_id) WHERE reservation_id IS NOT NULL")


def downgrade():
    op.execute("DROP INDEX IF EXISTS ux_avis_reservation")
    op.execute("DROP TABLE IF EXISTS demandes_proprietaire")
    op.execute("ALTER TABLE residences DROP COLUMN IF EXISTS archived_at")
