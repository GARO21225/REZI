#!/usr/bin/env bash
# REZI — active le HTTPS sur l'adresse IP du serveur, en une commande :
#     bash scripts/activer-https.sh            (adresse IP détectée)
#     bash scripts/activer-https.sh 1.2.3.4    (adresse IP donnée)
#
# - certificat Let's Encrypt gratuit pour l'adresse IP (valable 6 jours, renouvelé tout seul) ;
# - https://IP/ devient l'adresse du site ; http://IP/ y renvoie ; http://IP:8081/ continue de marcher ;
# - ne touche à AUCUNE donnée : .env est sauvegardé avant modification ;
# - si le certificat ne peut pas être obtenu, tout est remis exactement comme avant.
# Quand un nom de domaine sera acheté : voir docs/HTTPS.md (même mécanisme, avec -d domaine).
set -euo pipefail
cd "$(dirname "$0")/.."

IP="${1:-$(hostname -I | awk '{print $1}')}"
if ! [[ "$IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || [[ "$IP" =~ ^(10\.|127\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.) ]]; then
  echo "Adresse IP publique non trouvée (« $IP »). Relancez avec l'adresse : bash scripts/activer-https.sh 204.168.229.74" >&2
  exit 1
fi
[ -f .env ] || { echo "Fichier .env introuvable (lancer depuis /opt/stacks/REZI)." >&2; exit 1; }
if docker compose version >/dev/null 2>&1; then DC="docker compose"; else DC="docker-compose"; fi
echo "Adresse : $IP"

# 1) Les ports 80 et 443 doivent être libres (serveur partagé avec d'autres applications)
occupe=$(docker ps --format '{{.Names}} {{.Ports}}' | grep -E '0\.0\.0\.0:(80|443)->' | grep -v '^rezi_frontend ' || true)
if [ -n "$occupe" ] || { ss -ltnH 2>/dev/null | awk '{print $4}' | grep -qE '[:.](80|443)$' && ! docker ps --format '{{.Names}} {{.Ports}}' | grep -qE '^rezi_frontend .*:(80|443)->'; }; then
  echo "Les ports 80/443 sont déjà utilisés sur ce serveur :" >&2
  [ -n "$occupe" ] && echo "$occupe" >&2
  ss -ltnp 2>/dev/null | grep -E '[:.](80|443) ' >&2 || true
  echo "Rien n'a été modifié. Envoyez ce message pour que REZI passe derrière ce service." >&2
  exit 1
fi

# 2) Sauvegarde de .env puis réglages HTTPS
mkdir -p certificats/acme backups
cp .env "backups/env-avant-https-$(date +%Y%m%d-%H%M%S)"
ENV_AVANT=$(mktemp); cp .env "$ENV_AVANT"
regler() {  # regler CLE valeur : remplace la ligne CLE=… ou l'ajoute
  if grep -q "^$1=" .env; then sed -i "s#^$1=.*#$1=$2#" .env; else printf '%s=%s\n' "$1" "$2" >> .env; fi
}
compose_files=$(grep '^COMPOSE_FILE=' .env | cut -d= -f2- || true)
[ -n "$compose_files" ] || compose_files=docker-compose.yml
case ":$compose_files:" in *:docker-compose.https.yml:*) ;; *) compose_files="$compose_files:docker-compose.https.yml" ;; esac
regler COMPOSE_FILE "$compose_files"

retour_arriere() {
  echo "Échec : remise en l'état d'avant." >&2
  cp "$ENV_AVANT" .env
  COMPOSE_FILE= $DC -f docker-compose.yml up -d frontend >/dev/null 2>&1 || true
  $DC rm -sf certificats >/dev/null 2>&1 || true
  exit 1
}

# 3) nginx écoute sur le port 80 pour la vérification de Let's Encrypt
$DC up -d frontend || retour_arriere
echo ok > certificats/acme/rezi-test
sleep 3
if ! curl -sf "http://127.0.0.1/.well-known/acme-challenge/rezi-test" >/dev/null; then
  echo "Le port 80 ne répond pas (pare-feu du serveur ?)." >&2; retour_arriere
fi

# 4) Certificat pour l'adresse IP (profil « shortlived », obligatoire pour une IP)
$DC run --rm --entrypoint certbot certificats certonly --webroot -w /var/www/acme \
  --ip-address "$IP" --required-profile shortlived --cert-name rezi \
  --agree-tos --register-unsafely-without-email --non-interactive --keep-until-expiring \
  || { echo "Let's Encrypt a refusé (le port 80 doit être joignable depuis Internet : pare-feu Hetzner ?)." >&2; retour_arriere; }

# 5) Adresses publiques en https ; anciennes adresses de photos réécrites à la volée (sans toucher la base)
ancienne=$(grep '^PUBLIC_BASE_URL=' .env | cut -d= -f2- | awk '{print $1}' || true)
case "$ancienne" in http://*) regler REZI_ANCIENNE_ORIGINE "${ancienne%/}" ;; esac
regler PUBLIC_BASE_URL "https://$IP"   # nouvelles photos
regler APP_URL "https://$IP"            # liens des e-mails et retours de paiement

# 6) Redémarrage avec le HTTPS (le service « certificats » renouvelle ensuite tout seul)
$DC up -d --force-recreate frontend backend
$DC up -d certificats
docker ps --format '{{.Names}}' | grep -q '^rezi_taches$' && $DC up -d --force-recreate taches || true
sleep 5
code=$(curl -s -o /dev/null -w '%{http_code}' --resolve "$IP:443:127.0.0.1" "https://$IP/" || true)
echo "Contrôle https://$IP/ : HTTP $code"
[ "$code" = 200 ] || echo "Attention : réponse inattendue, voir « $DC logs frontend »." >&2
echo "Terminé. Ouvrez https://$IP/ (site), https://$IP/pro/ (espace pro), https://$IP/app/ (application)."
