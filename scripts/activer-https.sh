#!/usr/bin/env bash
# REZI — active le HTTPS sur SON PROPRE PORT, en une commande (serveur partagé avec d'autres applications) :
#     bash scripts/activer-https.sh                 → https://IP:8443
#     REZI_PORT_HTTPS=9443 bash scripts/activer-https.sh   (autre port)
#
# - ne prend NI le port 443 NI le port 80 des autres applications ;
# - certificat Let's Encrypt gratuit pour l'adresse IP, reconnu par tous les navigateurs (rien à installer
#   sur les téléphones, contrairement à un certificat « maison ») ; valable 6 jours, renouvelé tout seul ;
# - Let's Encrypt vérifie l'adresse IP UNIQUEMENT sur le port 80 : certbot l'ouvre quelques secondes
#   pendant la vérification puis le libère (s'il est occupé par une autre application, rien n'est changé) ;
# - http://IP:8081 continue de marcher ; aucune donnée touchée ; .env sauvegardé avant modification ;
# - en cas d'échec, tout est remis exactement comme avant.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${REZI_PORT_HTTPS:-8443}"
IP="${1:-$(hostname -I | awk '{print $1}')}"
if ! [[ "$IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || [[ "$IP" =~ ^(10\.|127\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.) ]]; then
  echo "Adresse IP publique non trouvée (« $IP »). Relancez avec l'adresse : bash scripts/activer-https.sh 204.168.229.74" >&2
  exit 1
fi
[ -f .env ] || { echo "Fichier .env introuvable (lancer depuis /opt/stacks/REZI)." >&2; exit 1; }
if docker compose version >/dev/null 2>&1; then DC="docker compose"; else DC="docker-compose"; fi
echo "Adresse : https://$IP:$PORT"

port_pris() {  # port_pris N : vrai si un programme écoute déjà sur ce port (hors REZI)
  ss -ltnH 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$1\$" && \
    ! docker ps --format '{{.Names}} {{.Ports}}' | grep -qE "^rezi_frontend .*:$1->"
}
qui() { docker ps --format '  {{.Names}} → {{.Ports}}' | grep -E ":$1->" || ss -ltnp 2>/dev/null | grep -E "[:.]$1 " || true; }

# 1) Le port HTTPS de REZI doit être libre ; le port 80 doit l'être pendant la vérification
if port_pris "$PORT"; then
  echo "Le port $PORT est déjà utilisé par :" >&2; qui "$PORT" >&2
  echo "Rien n'a été modifié. Choisissez un autre port : REZI_PORT_HTTPS=9443 bash scripts/activer-https.sh" >&2
  exit 1
fi
if port_pris 80; then
  echo "Le port 80 est occupé par une autre application :" >&2; qui 80 >&2
  echo "Let's Encrypt ne vérifie une adresse IP que sur le port 80. Rien n'a été modifié ; envoyez ce message." >&2
  exit 1
fi

# 2) Certificat (certbot ouvre le port 80 quelques secondes, profil « shortlived » obligatoire pour une IP)
mkdir -p certificats backups
docker run --rm --network host -v "$PWD/certificats":/etc/letsencrypt certbot/certbot:v5.10.0 \
  certonly --standalone --ip-address "$IP" --required-profile shortlived --cert-name rezi \
  --agree-tos --register-unsafely-without-email --non-interactive --keep-until-expiring \
  || { echo "Let's Encrypt n'a pas pu joindre le port 80 depuis Internet (pare-feu Hetzner : ouvrir les ports 80 et $PORT en TCP). Rien n'a été modifié." >&2; exit 1; }

# 3) Sauvegarde de .env puis réglages
cp .env "backups/env-avant-https-$(date +%Y%m%d-%H%M%S)"
ENV_AVANT=$(mktemp); cp .env "$ENV_AVANT"
regler() {  # regler CLE valeur : remplace la ligne CLE=… ou l'ajoute
  if grep -q "^$1=" .env; then sed -i "s#^$1=.*#$1=$2#" .env; else printf '%s=%s\n' "$1" "$2" >> .env; fi
}
compose_files=$(grep '^COMPOSE_FILE=' .env | cut -d= -f2- || true)
[ -n "$compose_files" ] || compose_files=docker-compose.yml
case ":$compose_files:" in *:docker-compose.https.yml:*) ;; *) compose_files="$compose_files:docker-compose.https.yml" ;; esac
regler COMPOSE_FILE "$compose_files"
regler REZI_PORT_HTTPS "$PORT"
# anciennes adresses de photos (http://IP:8081/…) réécrites à la volée en https, sans toucher la base
ancienne=$(grep '^PUBLIC_BASE_URL=' .env | cut -d= -f2- | awk '{print $1}' || true)
case "$ancienne" in http://*) ;; *) ancienne="http://$IP:8081" ;; esac   # valeur par défaut de docker-compose.yml
regler REZI_ANCIENNE_ORIGINE "${ancienne%/}"
regler PUBLIC_BASE_URL "https://$IP:$PORT"   # nouvelles photos
regler APP_URL "https://$IP:$PORT"           # liens des e-mails et retours de paiement

# 4) Redémarrage avec le HTTPS (le service « certificats » renouvelle ensuite tout seul)
if ! { $DC up -d --force-recreate frontend backend && $DC up -d certificats; }; then
  echo "Échec du redémarrage : remise de l'ancien .env." >&2
  cp "$ENV_AVANT" .env; $DC up -d --force-recreate frontend backend || true; exit 1
fi
docker ps --format '{{.Names}}' | grep -q '^rezi_taches$' && $DC up -d --force-recreate taches || true
sleep 5
code=$(curl -s -o /dev/null -w '%{http_code}' --resolve "$IP:$PORT:127.0.0.1" "https://$IP:$PORT/" || true)
echo "Contrôle https://$IP:$PORT/ : HTTP $code"
[ "$code" = 200 ] || echo "Attention : réponse inattendue, voir « $DC logs frontend »." >&2
echo "Terminé : https://$IP:$PORT/ (site) · https://$IP:$PORT/pro/ (espace pro) · https://$IP:$PORT/app/ (application)"
echo "L'ancienne adresse http://$IP:8081/ fonctionne toujours."
