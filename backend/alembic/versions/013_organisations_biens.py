"""Organisations (agences, agents) et biens immobiliers

Revision ID: 013_organisations_biens
Revises: 012_journal_audit
Create Date: 2026-12-08

Ajouts uniquement : organisations, membres, parcelles, bâtiments, niveaux, lots, biens,
médias, documents, mandats. Transition depuis l'ancien modèle : chaque résidence existante
reçoit un bien rattaché (mode « location_saisonniere », mêmes informations, photos copiées
en médias). Les résidences elles-mêmes ne sont pas modifiées.
"""
from alembic import op
import sqlalchemy as sa

revision = "013_organisations_biens"
down_revision = "012_journal_audit"
branch_labels = None
depends_on = None


def _ts(nom="created_at"):
    return sa.Column(nom, sa.DateTime(timezone=True), server_default=sa.func.now())


def upgrade():
    if "biens" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "organisations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nom", sa.String(200), nullable=False),
        sa.Column("type", sa.String(30), nullable=False),
        sa.Column("rccm", sa.String(60)), sa.Column("email", sa.String(200)), sa.Column("telephone", sa.String(40)),
        sa.Column("adresse", sa.String(300)), sa.Column("ville", sa.String(100)), sa.Column("logo_url", sa.String()),
        sa.Column("actif", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id")),
        _ts(),
    )
    op.create_table(
        "membres_organisation",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("actif", sa.Boolean(), nullable=False, server_default="true"),
        _ts(),
        sa.UniqueConstraint("organisation_id", "user_id", name="uq_membre_organisation"),
    )
    op.create_index("ix_membres_organisation_user", "membres_organisation", ["user_id"])

    op.create_table(
        "parcelles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id")),
        sa.Column("reference_cadastrale", sa.String(100)), sa.Column("numero_titre_foncier", sa.String(100)),
        sa.Column("commune", sa.String(100)), sa.Column("ville", sa.String(100)),
        sa.Column("surface_m2", sa.Numeric(14, 2)), sa.Column("source_geometrie", sa.String(200)),
        sa.Column("cree_par", sa.Integer(), sa.ForeignKey("users.id")),
        _ts(),
    )
    op.execute("ALTER TABLE parcelles ADD COLUMN geom geography(MULTIPOLYGON, 4326)")
    op.execute("CREATE INDEX idx_parcelles_geom ON parcelles USING gist (geom)")

    op.create_table(
        "batiments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id")),
        sa.Column("parcelle_id", sa.Integer(), sa.ForeignKey("parcelles.id")),
        sa.Column("nom", sa.String(200), nullable=False),
        sa.Column("adresse", sa.String(300)), sa.Column("ville", sa.String(100)),
        sa.Column("annee_construction", sa.Integer()), sa.Column("nb_niveaux", sa.Integer()),
        sa.Column("latitude", sa.Float()), sa.Column("longitude", sa.Float()),
        sa.Column("modele_3d_url", sa.String()),
        sa.Column("cree_par", sa.Integer(), sa.ForeignKey("users.id")),
        _ts(),
    )
    op.execute("ALTER TABLE batiments ADD COLUMN emprise geography(POLYGON, 4326)")
    op.execute("CREATE INDEX idx_batiments_emprise ON batiments USING gist (emprise)")
    op.create_table(
        "niveaux",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batiment_id", sa.Integer(), sa.ForeignKey("batiments.id"), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(100)), sa.Column("plan_url", sa.String()),
        sa.UniqueConstraint("batiment_id", "numero", name="uq_niveau_batiment_numero"),
    )
    op.create_table(
        "lots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batiment_id", sa.Integer(), sa.ForeignKey("batiments.id"), nullable=False),
        sa.Column("niveau_id", sa.Integer(), sa.ForeignKey("niveaux.id")),
        sa.Column("reference", sa.String(50), nullable=False),
        sa.Column("type", sa.String(30)), sa.Column("surface_m2", sa.Numeric(10, 2)), sa.Column("nb_pieces", sa.Integer()),
        _ts(),
        sa.UniqueConstraint("batiment_id", "reference", name="uq_lot_batiment_reference"),
    )

    op.create_table(
        "biens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(30), nullable=False, unique=True),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id")),
        sa.Column("proprietaire_user_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("cree_par", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("residence_id", sa.Integer(), sa.ForeignKey("residences.id"), unique=True),
        sa.Column("parcelle_id", sa.Integer(), sa.ForeignKey("parcelles.id")),
        sa.Column("batiment_id", sa.Integer(), sa.ForeignKey("batiments.id")),
        sa.Column("lot_id", sa.Integer(), sa.ForeignKey("lots.id")),
        sa.Column("titre", sa.String(200), nullable=False), sa.Column("description", sa.Text()),
        sa.Column("type_bien", sa.String(30), nullable=False), sa.Column("categorie", sa.String(20), nullable=False),
        sa.Column("mode", sa.String(30), nullable=False), sa.Column("statut", sa.String(20), nullable=False),
        sa.Column("luxe", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("prix_vente", sa.Numeric(16, 2)), sa.Column("loyer_mensuel", sa.Numeric(14, 2)),
        sa.Column("prix_nuit", sa.Numeric(14, 2)),
        sa.Column("devise", sa.String(3), nullable=False, server_default="XOF"),
        sa.Column("surface_terrain_m2", sa.Numeric(14, 2)), sa.Column("surface_batie_m2", sa.Numeric(12, 2)),
        sa.Column("nb_pieces", sa.Integer()), sa.Column("nb_chambres", sa.Integer()), sa.Column("nb_salles_eau", sa.Integer()),
        sa.Column("equipements", sa.JSON()),
        sa.Column("adresse", sa.String(300)), sa.Column("ville", sa.String(100)), sa.Column("commune", sa.String(100)),
        sa.Column("quartier", sa.String(100)), sa.Column("latitude", sa.Float()), sa.Column("longitude", sa.Float()),
        sa.Column("video_url", sa.String()), sa.Column("visite_360_url", sa.String()), sa.Column("modele_3d_url", sa.String()),
        _ts(), _ts("updated_at"), sa.Column("archived_at", sa.DateTime(timezone=True)),
    )
    op.execute("ALTER TABLE biens ALTER COLUMN updated_at DROP DEFAULT")
    op.execute("ALTER TABLE biens ADD COLUMN geom geography(POINT, 4326)")
    op.execute("CREATE INDEX idx_biens_geom ON biens USING gist (geom)")
    op.create_index("ix_biens_organisation", "biens", ["organisation_id"])
    op.create_index("ix_biens_recherche", "biens", ["statut", "mode", "type_bien"])
    op.execute("""
        CREATE OR REPLACE FUNCTION rezi_point_geom() RETURNS trigger AS $$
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
    op.execute("CREATE TRIGGER trg_bien_geom BEFORE INSERT OR UPDATE OF latitude, longitude ON biens "
               "FOR EACH ROW EXECUTE FUNCTION rezi_point_geom()")
    op.execute("CREATE SEQUENCE IF NOT EXISTS biens_reference_seq")

    op.create_table(
        "medias_bien",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bien_id", sa.Integer(), sa.ForeignKey("biens.id"), nullable=False),
        sa.Column("type", sa.String(20), nullable=False), sa.Column("url", sa.String(), nullable=False),
        sa.Column("titre", sa.String(200)), sa.Column("piece", sa.String(100)),
        sa.Column("ordre", sa.Integer(), nullable=False, server_default="0"),
        _ts(),
    )
    op.create_index("ix_medias_bien", "medias_bien", ["bien_id"])
    op.create_table(
        "documents_bien",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bien_id", sa.Integer(), sa.ForeignKey("biens.id"), nullable=False),
        sa.Column("type", sa.String(40), nullable=False), sa.Column("nom", sa.String(200), nullable=False),
        sa.Column("chemin", sa.String(), nullable=False), sa.Column("taille", sa.Integer()),
        sa.Column("public", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("depose_par", sa.Integer(), sa.ForeignKey("users.id")),
        _ts(),
    )
    op.create_index("ix_documents_bien", "documents_bien", ["bien_id"])
    op.create_table(
        "mandats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bien_id", sa.Integer(), sa.ForeignKey("biens.id"), nullable=False),
        sa.Column("organisation_id", sa.Integer(), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("type", sa.String(20), nullable=False), sa.Column("numero", sa.String(50)),
        sa.Column("date_debut", sa.Date(), nullable=False), sa.Column("date_fin", sa.Date()),
        sa.Column("commission_pct", sa.Numeric(5, 2)),
        sa.Column("statut", sa.String(20), nullable=False, server_default="actif"),
        _ts(),
    )
    op.create_index("ix_mandats_bien", "mandats", ["bien_id"])

    # ── Transition : un bien pour chaque résidence existante ──
    op.execute("""
        INSERT INTO biens (reference, proprietaire_user_id, cree_par, residence_id, titre, description, type_bien,
                           categorie, mode, statut, prix_nuit, devise, surface_batie_m2, nb_pieces, nb_chambres,
                           nb_salles_eau, equipements, adresse, ville, commune, quartier, latitude, longitude,
                           created_at, archived_at)
        SELECT 'RZ-' || to_char(COALESCE(r.created_at, now()), 'YYYY') || '-' || lpad(nextval('biens_reference_seq')::text, 6, '0'),
               r.proprietaire_id, r.proprietaire_id, r.id, r.titre, r.description,
               CASE WHEN r.type_logement IN ('appartement','maison','villa','studio','duplex','chambre','hotel')
                    THEN r.type_logement ELSE 'autre' END,
               'residentiel', 'location_saisonniere',
               CASE WHEN r.archived_at IS NOT NULL OR NOT COALESCE(r.disponible, true) THEN 'indisponible' ELSE 'disponible' END,
               r.prix_par_nuit, COALESCE(r.devise, 'XOF'), r.superficie, NULL, r.nb_chambres, r.nb_salles_bain,
               r.equipements, r.adresse, r.ville, r.commune, r.quartier, r.latitude, r.longitude,
               COALESCE(r.created_at, now()), r.archived_at
        FROM residences r ORDER BY r.id
    """)
    op.execute("""
        INSERT INTO medias_bien (bien_id, type, url, titre, ordre)
        SELECT b.id, 'photo', r.photo_facade_url, 'Façade', 0
        FROM biens b JOIN residences r ON r.id = b.residence_id WHERE r.photo_facade_url IS NOT NULL
    """)
    op.execute("""
        INSERT INTO medias_bien (bien_id, type, url, ordre)
        SELECT b.id, 'photo', p.url, p.ordre
        FROM biens b JOIN residences r ON r.id = b.residence_id,
             LATERAL json_array_elements_text(COALESCE(r.photos_supplementaires, '[]'::json)) WITH ORDINALITY AS p(url, ordre)
    """)


def downgrade():
    for t in ("mandats", "documents_bien", "medias_bien", "biens", "lots", "niveaux", "batiments", "parcelles",
              "membres_organisation", "organisations"):
        op.execute(f"DROP TABLE IF EXISTS {t}")
    op.execute("DROP SEQUENCE IF EXISTS biens_reference_seq")
    op.execute("DROP FUNCTION IF EXISTS rezi_point_geom()")
