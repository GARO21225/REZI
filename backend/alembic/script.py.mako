"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}

Règles du projet : migrations ADDITIVES (ajouts de tables, colonnes, index) et IDEMPOTENTES
(sans effet si déjà appliquées : vérifier l'existence avant de créer). Toute
suppression ou transformation de données doit être justifiée ici et validée avant usage.
"""
from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = ${repr(branch_labels)}
depends_on = ${repr(depends_on)}


def upgrade():
    ${upgrades if upgrades else "pass"}


def downgrade():
    ${downgrades if downgrades else "pass"}
