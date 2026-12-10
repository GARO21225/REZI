#!/bin/bash
# ═══════════════════════════════════════════════════════
# REZI — Mise à jour du VPS
#   1. sauvegarde (obligatoire sauf --skip-backup)
#   2. récupération du code (branche main par défaut)
#   3. reconstruction et redémarrage ; les migrations Alembic sont appliquées par le
#      conteneur backend à son démarrage (alembic upgrade head)
#   4. contrôle de santé à travers nginx (port 8081)
# En cas d'échec : AUCUNE restauration automatique de la base (elle effacerait les
# données écrites depuis la dernière sauvegarde). Le script s'arrête, affiche les
# journaux et indique la marche à suivre (backup/restore.sh, sans destruction).
# ═══════════════════════════════════════════════════════
set -euo pipefail

BRANCH="main"; SKIP_BACKUP=false
DEPLOY_DIR="${DEPLOY_DIR:-/opt/rezi}"
for arg in "$@"; do
  case $arg in
    --branch=*) BRANCH="${arg#*=}" ;;
    --skip-backup) SKIP_BACKUP=true ;;
  esac
done

cd "$DEPLOY_DIR"
if docker compose version >/dev/null 2>&1; then DC="docker compose"; else DC="docker-compose"; fi
log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1"; }

if [ "$SKIP_BACKUP" = false ]; then
  log "💾 Sauvegarde préventive"
  bash backup/backup.sh || { log "❌ Sauvegarde échouée : mise à jour annulée."; exit 1; }
fi

git fetch origin "$BRANCH"
ACTUEL=$(git rev-parse HEAD); NOUVEAU=$(git rev-parse "origin/$BRANCH")
[ "$ACTUEL" = "$NOUVEAU" ] && { log "Déjà à jour."; exit 0; }
git log --oneline "$ACTUEL..$NOUVEAU"
read -r -p "Appliquer ces changements ? (oui/non) : " OK
[ "$OK" = "oui" ] || { log "Annulé."; exit 0; }
git merge --ff-only "origin/$BRANCH"

log "🐳 Reconstruction et redémarrage"
$DC up -d --build

log "⏳ Attente du backend (migrations comprises)…"
for i in $(seq 1 45); do
  if $DC exec -T backend python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)" 2>/dev/null; then
    log "✅ Backend opérationnel : $(git rev-parse --short HEAD)"
    git tag -a "deploy-$(date +%Y%m%d-%H%M)" -m "Déploiement $(date)" 2>/dev/null || true
    exit 0
  fi
  sleep 2
done

log "❌ Le backend ne répond pas. Derniers journaux :"
$DC logs --tail=60 backend || true
cat <<MSG
Rien n'a été restauré automatiquement. Pistes :
  - configuration refusée (SECRET_KEY vide, PAYMENT_MODE…) : corriger .env puis « $DC up -d »
  - revenir au code précédent : git checkout $ACTUEL && $DC up -d --build
    (une migration déjà appliquée reste en place ; elles sont toutes additives)
  - restaurer une sauvegarde SANS rien effacer : bash backup/restore.sh --latest
MSG
exit 1
