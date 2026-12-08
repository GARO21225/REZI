"""PostGIS : position géographique des résidences

Revision ID: 010_postgis
Revises: 009_notifications
Create Date: 2026-12-08

Ajouts uniquement :
  - extension postgis (l'image de base de données du projet, postgis/postgis, la fournit) ;
  - colonne residences.geom (geography Point 4326) calculée depuis latitude/longitude, qui
    restent la source saisie ; un déclencheur la tient à jour à chaque écriture ;
  - index spatial GiST pour les recherches par rayon (ST_DWithin).
"""
from alembic import op
import sqlalchemy as sa

revision = "010_postgis"
down_revision = "009_notifications"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    disponible = conn.execute(sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'postgis'")).scalar()
    if not disponible:
        raise RuntimeError(
            "L'extension PostgreSQL « postgis » n'est pas installée sur ce serveur de base de données. "
            "Utilisez l'image postgis/postgis (docker-compose.yml) ou installez postgresql-<version>-postgis-3."
        )
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    if "geom" not in {c["name"] for c in sa.inspect(conn).get_columns("residences")}:
        op.execute("ALTER TABLE residences ADD COLUMN geom geography(POINT, 4326)")
    op.execute("""
        CREATE OR REPLACE FUNCTION rezi_residence_geom() RETURNS trigger AS $$
        BEGIN
          IF NEW.latitude IS NULL OR NEW.longitude IS NULL
             OR NEW.latitude NOT BETWEEN -90 AND 90 OR NEW.longitude NOT BETWEEN -180 AND 180 THEN
            NEW.geom := NULL;
          ELSE
            NEW.geom := ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326)::geography;
          END IF;
          RETURN NEW;
        END $$ LANGUAGE plpgsql
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_residence_geom ON residences")
    op.execute("""
        CREATE TRIGGER trg_residence_geom BEFORE INSERT OR UPDATE OF latitude, longitude ON residences
        FOR EACH ROW EXECUTE FUNCTION rezi_residence_geom()
    """)
    # Remplissage des résidences existantes (le déclencheur recalcule geom)
    op.execute("UPDATE residences SET latitude = latitude WHERE geom IS NULL")
    op.execute("CREATE INDEX IF NOT EXISTS idx_residences_geom ON residences USING gist (geom)")


def downgrade():
    op.execute("DROP INDEX IF EXISTS idx_residences_geom")
    op.execute("DROP TRIGGER IF EXISTS trg_residence_geom ON residences")
    op.execute("DROP FUNCTION IF EXISTS rezi_residence_geom()")
    op.execute("ALTER TABLE residences DROP COLUMN IF EXISTS geom")
