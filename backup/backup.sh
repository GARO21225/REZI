#!/bin/bash
# ═══════════════════════════════════════════════════════
# REZI — Sauvegarde de la base PostgreSQL et des fichiers téléversés
#
# Tout passe par les conteneurs Docker (la base n'est pas exposée sur l'hôte et les
# fichiers sont dans le volume Docker « uploads ») :
#   - base    : pg_dump au format custom, exécuté DANS le conteneur db ;
#   - fichiers: archive tar du dossier /app/uploads du conteneur backend.
# Chaque sauvegarde est relue (pg_restore --list) : une archive illisible est signalée.
# Conservation : toutes les sauvegardes des RETENTION_DAYS derniers jours + la première
# de chaque mois, gardée sans limite de durée.
#
# Cron (lancé par scripts/setup.sh) :  0 2 * * * /opt/rezi/backup/backup.sh
# ═══════════════════════════════════════════════════════
set -euo pipefail

DEPLOY_DIR="${DEPLOY_DIR:-/opt/rezi}"
DB_NAME="${DB_NAME:-rezi}"
DB_USER="${DB_USER:-postgres}"
BACKUP_DIR="${BACKUP_DIR:-$DEPLOY_DIR/backups/db}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
BACKUP_REMOTE="${BACKUP_REMOTE:-}"   # ex : user@serveur-secours:/backups/rezi
S3_BUCKET="${S3_BUCKET:-}"           # ex : s3://rezi-backups
ALERT_WEBHOOK="${ALERT_WEBHOOK:-}"
LOG_FILE="${LOG_FILE:-/var/log/rezi/backup.log}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
DUMP_FILE="${BACKUP_DIR}/rezi_${TIMESTAMP}.dump"
UPLOADS_FILE="${BACKUP_DIR}/uploads_${TIMESTAMP}.tar.gz"

cd "$DEPLOY_DIR"
if docker compose version >/dev/null 2>&1; then DC="docker compose"; else DC="docker-compose"; fi

mkdir -p "$BACKUP_DIR" "$(dirname "$LOG_FILE")"
log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"; }
alerte() {
  log "❌ $1"
  [ -n "$ALERT_WEBHOOK" ] && curl -s -X POST "$ALERT_WEBHOOK" -H 'Content-type: application/json' \
    -d "{\"text\":\"🚨 REZI sauvegarde : $1\"}" >/dev/null || true
  exit 1
}

log "=== SAUVEGARDE REZI ${TIMESTAMP} ==="

# ── 1. Base de données ──
$DC exec -T db pg_dump -U "$DB_USER" -d "$DB_NAME" --format=custom --compress=9 > "${DUMP_FILE}.part" \
  || alerte "pg_dump a échoué"
mv "${DUMP_FILE}.part" "$DUMP_FILE"
# Relecture de l'archive : une sauvegarde illisible ne vaut rien.
$DC exec -T db pg_restore --list < "$DUMP_FILE" > /dev/null || alerte "archive illisible : $DUMP_FILE"
TABLES=$($DC exec -T db pg_restore --list < "$DUMP_FILE" | grep -c " TABLE DATA " || true)
log "✅ Base → $(basename "$DUMP_FILE") ($(du -h "$DUMP_FILE" | cut -f1), ${TABLES} tables)"

# ── 2. Fichiers téléversés (photos, documents) ──
if $DC exec -T backend test -d /app/uploads; then
  $DC exec -T backend tar -czf - -C /app uploads > "${UPLOADS_FILE}.part" || alerte "archive des fichiers échouée"
  mv "${UPLOADS_FILE}.part" "$UPLOADS_FILE"
  gzip -t "$UPLOADS_FILE" || alerte "archive des fichiers corrompue"
  log "✅ Fichiers → $(basename "$UPLOADS_FILE") ($(du -h "$UPLOADS_FILE" | cut -f1))"
else
  log "⚠️  Conteneur backend arrêté : fichiers non sauvegardés cette fois"
fi

# ── 3. Copie hors du serveur ──
if [ -n "$BACKUP_REMOTE" ]; then
  scp -q "$DUMP_FILE" "$BACKUP_REMOTE/" || alerte "copie vers $BACKUP_REMOTE échouée"
  [ -f "$UPLOADS_FILE" ] && { scp -q "$UPLOADS_FILE" "$BACKUP_REMOTE/" || alerte "copie des fichiers échouée"; }
  log "✅ Copie distante OK"
fi
if [ -n "$S3_BUCKET" ]; then
  aws s3 cp "$DUMP_FILE" "${S3_BUCKET}/db/" --storage-class STANDARD_IA || alerte "envoi S3 échoué"
  [ -f "$UPLOADS_FILE" ] && aws s3 cp "$UPLOADS_FILE" "${S3_BUCKET}/uploads/" --storage-class STANDARD_IA
  log "✅ Copie S3 OK"
fi

# ── 4. Conservation : RETENTION_DAYS jours + 1re sauvegarde de chaque mois pour toujours ──
for prefixe in rezi uploads; do
  for f in $(find "$BACKUP_DIR" -maxdepth 1 -name "${prefixe}_*" -type f -mtime +"$RETENTION_DAYS" | sort); do
    mois=$(basename "$f" | grep -oE '[0-9]{6}' | head -1)
    premiere=$(ls "$BACKUP_DIR"/${prefixe}_${mois}* 2>/dev/null | sort | head -1)
    [ "$f" != "$premiere" ] && rm -f "$f"
  done
done

log "📊 $(ls "$BACKUP_DIR"/rezi_*.dump 2>/dev/null | wc -l) sauvegardes de base conservées ($(du -sh "$BACKUP_DIR" | cut -f1))"
[ -n "$ALERT_WEBHOOK" ] && curl -s -X POST "$ALERT_WEBHOOK" -H 'Content-type: application/json' \
  -d "{\"text\":\"✅ REZI sauvegarde OK — ${TIMESTAMP}\"}" >/dev/null || true
log "=== SAUVEGARDE TERMINÉE ==="
