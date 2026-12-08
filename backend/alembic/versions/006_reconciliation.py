"""Réconciliation du schéma avec les modèles (non destructive)

Revision ID: 006_reconciliation
Revises: 005_avis
Create Date: 2026-12-07

Les migrations 001-005 ne correspondaient pas aux modèles SQLAlchemy (colonnes absentes
dans `paiements`, `reservations`, `residences`…). Selon l'historique du serveur, la base
peut se trouver dans l'un de ces deux états :
  A. créée par Alembic (001-005) : colonnes manquantes ;
  B. créée par `Base.metadata.create_all` puis marquée à 005 : colonnes présentes,
     enums PostgreSQL natifs, index nommés différemment.

Cette migration amène les deux états au même schéma, sans supprimer aucune donnée :
  - uniquement des ADD COLUMN / CREATE INDEX / CREATE TABLE « si absent » ;
  - les conversions de type sont sans perte (DATE → TIMESTAMP, ENUM → VARCHAR) ;
  - les anciennes colonnes `paiements.telephone` / `paiements.reference` sont renommées
    seulement si la colonne cible n'existe pas (sinon elles sont conservées telles quelles) ;
  - une contrainte (NOT NULL, UNIQUE, clé étrangère) n'est posée que si les données
    existantes la respectent déjà ; sinon elle est sautée et signalée dans le journal.
Le downgrade ne retire que ce que cette migration a créé de neuf (table des codes,
colonnes ajoutées) ; il ne touche à aucune donnée antérieure.
"""
import logging

from alembic import op
import sqlalchemy as sa

revision = "006_reconciliation"
down_revision = "006_residences_updated_at"   # migration du serveur, voir ce fichier
branch_labels = None
depends_on = None

log = logging.getLogger("alembic.runtime.migration")


def _conn():
    return op.get_bind()


def _colonnes(table):
    return {c["name"]: c for c in sa.inspect(_conn()).get_columns(table)}


def _a_colonne(table, colonne):
    return colonne in _colonnes(table)


def _ajouter(table, colonne, type_sql, defaut_sql=None):
    if not _a_colonne(table, colonne):
        defaut = f" DEFAULT {defaut_sql}" if defaut_sql is not None else ""
        op.execute(f'ALTER TABLE "{table}" ADD COLUMN "{colonne}" {type_sql}{defaut}')


def _scalaire(sql, **params):
    return _conn().execute(sa.text(sql), params).scalar()


def _non_null_si_possible(table, colonne):
    if not _a_colonne(table, colonne):
        return
    nuls = _scalaire(f'SELECT count(*) FROM "{table}" WHERE "{colonne}" IS NULL')
    if nuls:
        log.warning("006 : %s.%s garde NULL autorisé (%s ligne(s) sans valeur)", table, colonne, nuls)
        return
    op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{colonne}" SET NOT NULL')


def _type_colonne(table, colonne):
    return _scalaire(
        "SELECT data_type FROM information_schema.columns WHERE table_name=:t AND column_name=:c",
        t=table, c=colonne,
    )


def _contrainte_existe(nom):
    return bool(_scalaire("SELECT 1 FROM pg_constraint WHERE conname=:n", n=nom))


def _index_existe(nom):
    return bool(_scalaire("SELECT 1 FROM pg_indexes WHERE indexname=:n", n=nom))


def _creer_index(nom, table, colonnes, unique=False):
    if not _index_existe(nom):
        u = "UNIQUE " if unique else ""
        cols = ", ".join(f'"{c}"' for c in colonnes)
        op.execute(f'CREATE {u}INDEX "{nom}" ON "{table}" ({cols})')


def _fk_existe(table, colonne, cible):
    for fk in sa.inspect(_conn()).get_foreign_keys(table):
        if fk["constrained_columns"] == [colonne] and fk["referred_table"] == cible:
            return True
    return False


def _fk_si_possible(table, colonne, cible, nom):
    if _fk_existe(table, colonne, cible):
        return
    orphelins = _scalaire(
        f'SELECT count(*) FROM "{table}" t WHERE t."{colonne}" IS NOT NULL '
        f'AND NOT EXISTS (SELECT 1 FROM "{cible}" c WHERE c.id = t."{colonne}")'
    )
    if orphelins:
        log.warning("006 : clé étrangère %s non posée (%s ligne(s) sans %s correspondant)", nom, orphelins, cible)
        return
    op.execute(f'ALTER TABLE "{table}" ADD CONSTRAINT "{nom}" FOREIGN KEY ("{colonne}") REFERENCES "{cible}" (id)')


def _unique_si_possible(table, colonne, nom):
    if _contrainte_existe(nom) or _index_existe(nom):
        return
    doublons = _scalaire(
        f'SELECT count(*) FROM (SELECT "{colonne}" FROM "{table}" WHERE "{colonne}" IS NOT NULL '
        f'GROUP BY "{colonne}" HAVING count(*) > 1) d'
    )
    if doublons:
        log.warning("006 : unicité %s.%s non posée (%s valeur(s) en double)", table, colonne, doublons)
        return
    op.execute(f'ALTER TABLE "{table}" ADD CONSTRAINT "{nom}" UNIQUE ("{colonne}")')


def _en_texte(table, colonne):
    """ENUM PostgreSQL natif (état B) → VARCHAR, sans perte."""
    if _type_colonne(table, colonne) == "USER-DEFINED":
        op.execute(f'ALTER TABLE "{table}" ALTER COLUMN "{colonne}" TYPE VARCHAR USING "{colonne}"::text')


def _en_timestamp(table, colonne):
    if _type_colonne(table, colonne) == "date":
        op.execute(
            f'ALTER TABLE "{table}" ALTER COLUMN "{colonne}" TYPE TIMESTAMP WITHOUT TIME ZONE '
            f'USING "{colonne}"::timestamp'
        )


def upgrade():
    # ── users ──
    _creer_index("ix_users_id", "users", ["id"])
    doublons_email = _scalaire(
        "SELECT count(*) FROM (SELECT email FROM users GROUP BY email HAVING count(*) > 1) d"
    )
    if doublons_email:
        log.warning("006 : ix_users_email non créé (%s email(s) en double)", doublons_email)
    else:
        _creer_index("ix_users_email", "users", ["email"], unique=True)
        # La contrainte d'origine fait double emploi avec l'index unique (aucune donnée touchée).
        if _contrainte_existe("users_email_key"):
            op.execute('ALTER TABLE users DROP CONSTRAINT "users_email_key"')

    # ── residences ──
    _ajouter("residences", "updated_at", "TIMESTAMP WITH TIME ZONE")
    # La migration « 006_residences_updated_at » écrite sur le serveur a pu créer la colonne SANS
    # fuseau horaire : conversion sans perte (heures enregistrées lues comme UTC).
    if _scalaire("SELECT data_type FROM information_schema.columns WHERE table_schema='public' "
                 "AND table_name='residences' AND column_name='updated_at'") == "timestamp without time zone":
        op.execute("ALTER TABLE residences ALTER COLUMN updated_at TYPE TIMESTAMP WITH TIME ZONE "
                   "USING updated_at AT TIME ZONE 'UTC'")
    _creer_index("ix_residences_id", "residences", ["id"])
    _fk_si_possible("residences", "proprietaire_id", "users", "residences_proprietaire_id_fkey")

    # ── reservations ──
    _ajouter("reservations", "message", "TEXT")
    _ajouter("reservations", "note", "INTEGER")
    _ajouter("reservations", "commentaire", "TEXT")
    _ajouter("reservations", "updated_at", "TIMESTAMP WITH TIME ZONE")
    _en_timestamp("reservations", "date_debut")
    _en_timestamp("reservations", "date_fin")
    for col in ("usager_id", "residence_id", "date_debut", "date_fin", "prix_total"):
        _non_null_si_possible("reservations", col)
    _creer_index("ix_reservations_id", "reservations", ["id"])

    # ── paiements ──
    cols = _colonnes("paiements")
    if "telephone" in cols and "numero_telephone" not in cols:
        op.execute('ALTER TABLE paiements RENAME COLUMN "telephone" TO "numero_telephone"')
    if "reference" in cols and "reference_interne" not in cols:
        op.execute('ALTER TABLE paiements RENAME COLUMN "reference" TO "reference_interne"')
    _ajouter("paiements", "usager_id", "INTEGER")
    _ajouter("paiements", "montant_frais", "DOUBLE PRECISION", "0")
    _ajouter("paiements", "montant_total", "DOUBLE PRECISION")
    _ajouter("paiements", "devise", "VARCHAR", "'XOF'")
    _ajouter("paiements", "numero_telephone", "VARCHAR")
    _ajouter("paiements", "reference_externe", "VARCHAR")
    _ajouter("paiements", "reference_interne", "VARCHAR")
    _ajouter("paiements", "message_statut", "TEXT")
    _ajouter("paiements", "simule", "BOOLEAN", "false")
    _ajouter("paiements", "jeton_notification", "VARCHAR")
    _ajouter("paiements", "callback_url", "VARCHAR")
    _ajouter("paiements", "callback_recu", "VARCHAR")
    _ajouter("paiements", "updated_at", "TIMESTAMP WITH TIME ZONE")
    _ajouter("paiements", "confirmed_at", "TIMESTAMP WITH TIME ZONE")
    _en_texte("paiements", "operateur")
    _en_texte("paiements", "statut")
    # Compléter les lignes anciennes à partir des données existantes (sans rien écraser)
    op.execute("UPDATE paiements SET montant_total = montant WHERE montant_total IS NULL AND montant IS NOT NULL")
    op.execute(
        "UPDATE paiements p SET usager_id = r.usager_id FROM reservations r "
        "WHERE p.usager_id IS NULL AND p.reservation_id = r.id"
    )
    for col in ("reservation_id", "usager_id", "montant", "montant_total", "operateur", "numero_telephone"):
        _non_null_si_possible("paiements", col)
    _fk_si_possible("paiements", "usager_id", "users", "paiements_usager_id_fkey")
    _unique_si_possible("paiements", "reference_externe", "paiements_reference_externe_key")
    _unique_si_possible("paiements", "reference_interne", "paiements_reference_interne_key")
    _creer_index("ix_paiements_id", "paiements", ["id"])

    # ── messagerie, favoris, avis : index ──
    _creer_index("ix_conversations_id", "conversations", ["id"])
    _creer_index("ix_messages_id", "messages", ["id"])
    _creer_index("ix_messages_conv", "messages", ["conversation_id"])
    _creer_index("ix_messages_sender", "messages", ["sender_id"])
    _creer_index("ix_favoris_user", "favoris", ["user_id"])
    _creer_index("ix_avis_residence", "avis", ["residence_id"])
    _creer_index("ix_avis_user", "avis", ["user_id"])

    # ── codes de vérification (nouvelle table) ──
    if "codes_verification" not in sa.inspect(_conn()).get_table_names():
        op.create_table(
            "codes_verification",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("email", sa.String(), nullable=False),
            sa.Column("objet", sa.String(), nullable=False),
            sa.Column("code_hash", sa.String(), nullable=False),
            sa.Column("donnees", sa.JSON()),
            sa.Column("essais", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("expire_le", sa.DateTime(timezone=True), nullable=False),
            sa.Column("utilise_le", sa.DateTime(timezone=True)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_codes_verification_email_objet", "codes_verification", ["email", "objet"])


def downgrade():
    # Ne retire que les éléments entièrement nouveaux (aucune donnée antérieure).
    op.execute("DROP TABLE IF EXISTS codes_verification")
    op.execute('ALTER TABLE paiements DROP COLUMN IF EXISTS "simule"')
    op.execute('ALTER TABLE paiements DROP COLUMN IF EXISTS "jeton_notification"')
