#!/bin/bash
# ═══════════════════════════════════════════════════════
# REZI — Restauration SANS DESTRUCTION
#
#   ./restore.sh [fichier.dump | --latest]
#       Restaure la sauvegarde dans une base NEUVE « rezi_restauration_<date> » et affiche
#       son contenu. La base de production n'est pas touchée.
#
#   ./restore.sh --basculer rezi_restauration_<date>
#       Après vérification : arrête le backend, renomme la base actuelle en
#       « rezi_avant_<date> » (CONSERVÉE, rien n'est supprimé), met la base restaurée à
#       sa place, relance le backend. Demande de taper RESTAURER.
#
# Aucun DROP DATABASE dans ce script. Les anciennes bases se suppriment à la main,
# une fois la restauration validée.
# ═══════════════════════════════════════════════════════
set -euo pipefail

DEPLOY_DIR="${DEPLOY_DIR:-/opt/rezi}"
DB_NAME="${DB_NAME:-rezi}"
DB_USER="${DB_USER:-postgres}"
BACKUP_DIR="${BACKUP_DIR:-$DEPLOY_DIR/backups/db}"
STAMP=$(date +%Y%m%d_%H%M%S)

cd "$DEPLOY_DIR"
if docker compose version >/dev/null 2>&1; then DC="docker compose"; else DC="docker-compose"; fi
log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1"; }
psql_db() { $DC exec -T db psql -U "$DB_USER" -v ON_ERROR_STOP=1 "$@"; }
compter() {
  for t in users residences reservations paiements messages; do
    printf "   %-14s %s\n" "$t" "$(psql_db -d "$1" -tAc "SELECT count(*) FROM $t" 2>/dev/null || echo '—')"
  done
}

if [ "${1:-}" = "--basculer" ]; then
  CIBLE="${2:?Indiquez la base restaurée à mettre en service}"
  [[ "$CIBLE" == rezi_restauration_* ]] || { log "❌ Base inattendue : $CIBLE"; exit 1; }
  log "Base actuelle ($DB_NAME) :"; compter "$DB_NAME"
  log "Base restaurée ($CIBLE) :"; compter "$CIBLE"
  read -r -p "Tapez RESTAURER pour mettre $CIBLE en service (l'actuelle sera conservée sous rezi_avant_${STAMP}) : " OK
  [ "$OK" = "RESTAURER" ] || { log "Annulé."; exit 0; }
  $DC stop backend
  psql_db -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('$DB_NAME','$CIBLE') AND pid <> pg_backend_pid();" >/dev/null
  psql_db -d postgres -c "ALTER DATABASE \"$DB_NAME\" RENAME TO \"rezi_avant_${STAMP}\";"
  psql_db -d postgres -c "ALTER DATABASE \"$CIBLE\" RENAME TO \"$DB_NAME\";"
  $DC start backend
  log "✅ $CIBLE est en service. Ancienne base conservée : rezi_avant_${STAMP}"
  log "   Fichiers téléversés : restaurez-les si besoin depuis uploads_<date>.tar.gz (voir docs/BACKUP_STRATEGY.md)."
  exit 0
fi

if [ "${1:-}" = "--latest" ]; then
  FICHIER=$(ls -t "$BACKUP_DIR"/rezi_*.dump 2>/dev/null | head -1 || true)
elif [ -n "${1:-}" ]; then
  FICHIER="$1"
else
  ls -lh "$BACKUP_DIR"/rezi_*.dump 2>/dev/null | awk '{print $9" ("$5")"}'
  read -r -p "Chemin de la sauvegarde à restaurer : " FICHIER
fi
[ -f "${FICHIER:-}" ] || { log "❌ Sauvegarde introuvable : ${FICHIER:-aucune}"; exit 1; }

$DC exec -T db pg_restore --list < "$FICHIER" > /dev/null || { log "❌ Archive illisible : $FICHIER"; exit 1; }
CIBLE="rezi_restauration_${STAMP}"
log "Restauration de $(basename "$FICHIER") dans la base neuve $CIBLE (production non touchée)…"
psql_db -d postgres -c "CREATE DATABASE \"$CIBLE\";"
psql_db -d "$CIBLE" -c "CREATE EXTENSION IF NOT EXISTS postgis;" >/dev/null 2>&1 || true
$DC exec -T db pg_restore -U "$DB_USER" -d "$CIBLE" --no-owner --no-acl < "$FICHIER"
log "✅ Restauré. Contenu de $CIBLE :"
compter "$CIBLE"
log "Pour la mettre en service : $0 --basculer $CIBLE"
