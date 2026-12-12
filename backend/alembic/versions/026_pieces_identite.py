"""Pièces d'identité : vrai circuit de vérification (envoi au serveur, contrôle par un administrateur)

Revision ID: 026_pieces_identite
Revises: 025_sejours

Additive : trois colonnes sur users. Le statut des comptes existants est DÉDUIT de ce qui existe déjà
(documents_verified → « verifiee » ; pièce déjà enregistrée mais non vérifiée → « a_verifier ») ; aucune
donnée n'est effacée ni modifiée ailleurs.
"""
from alembic import op
import sqlalchemy as sa

revision = "026_pieces_identite"
down_revision = "025_sejours"
branch_labels = None
depends_on = None


def upgrade():
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}
    if "pieces_statut" not in cols:
        op.add_column("users", sa.Column("pieces_statut", sa.String(20), nullable=False, server_default="aucune"))
        op.execute("UPDATE users SET pieces_statut = 'verifiee' WHERE documents_verified IS TRUE")
        op.execute("UPDATE users SET pieces_statut = 'a_verifier' WHERE documents_verified IS NOT TRUE "
                   "AND carte_identite_url IS NOT NULL AND carte_identite_url <> ''")
    if "pieces_motif" not in cols:
        op.add_column("users", sa.Column("pieces_motif", sa.String(300), nullable=True))
    if "pieces_envoyees_le" not in cols:
        op.add_column("users", sa.Column("pieces_envoyees_le", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    for c in ("pieces_envoyees_le", "pieces_motif", "pieces_statut"):
        op.drop_column("users", c)
