#!/usr/bin/env bash
# REZI — passe le port habituel de REZI en HTTPS, en une commande :
#     bash scripts/activer-https.sh            → https://IP:8081  (IP détectée)
#     bash scripts/activer-https.sh 1.2.3.4    (adresse IP donnée)
#
# - même port qu'aujourd'hui (8081) : « http://IP:8081 » tapé par habitude renvoie vers « https://IP:8081 » ;
# - ne prend NI le port 443 NI le port 80 des autres applications du serveur ;
# - certificat Let's Encrypt gratuit pour l'adresse IP, reconnu par tous les navigateurs et téléphones (rien à
#   installer sur chaque appareil) ; valable 6 jours, renouvelé tout seul ;
# - Let's Encrypt vérifie une adresse IP UNIQUEMENT sur le port 80 : certbot l'ouvre quelques secondes pendant
#   la vérification puis le libère (s'il est occupé par une autre application, rien n'est changé) ;
# - aucune donnée touchée ; .env sauvegardé avant modification ; en cas d'échec, tout est remis comme avant.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT=8081
IP="${1:-$(hostname -I | awk '{print $1}')}"
if ! [[ "$IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || [[ "$IP" =~ ^(10\.|127\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.) ]]; then
  echo "Adresse IP publique non trouvée (« $IP »). Relancez avec l'adresse : bash scripts/activer-https.sh 204.168.229.74" >&2
  exit 1
fi
[ -f .env ] || { echo "Fichier .env introuvable (lancer depuis /opt/stacks/REZI)." >&2; exit 1; }
if docker compose version >/dev/null 2>&1; then DC="docker compose"; else DC="docker-compose"; fi
echo "Adresse : https://$IP:$PORT"

# 1) Le port 80 doit être libre pendant les quelques secondes de la vérification
if ss -ltnH 2>/dev/null | awk '{print $4}' | grep -qE '[:.]80$'; then
  echo "Le port 80 est occupé par une autre application :" >&2
  docker ps --format '  {{.Names}} → {{.Ports}}' | grep -E ':80->' >&2 || ss -ltnp 2>/dev/null | grep -E '[:.]80 ' >&2 || true
  echo "Let's Encrypt ne vérifie une adresse IP que sur le port 80. Rien n'a été modifié ; envoyez ce message." >&2
  exit 1
fi

# 2) Certificat (profil « shortlived », obligatoire pour une adresse IP)
mkdir -p certificats backups
docker run --rm --network host -v "$PWD/certificats":/etc/letsencrypt certbot/certbot:v5.10.0 \
  certonly --standalone --ip-address "$IP" --required-profile shortlived --cert-name rezi \
  --agree-tos --register-unsafely-without-email --non-interactive --keep-until-expiring \
  || { echo "Let's Encrypt n'a pas pu joindre le port 80 depuis Internet (pare-feu Hetzner : ouvrir TCP 80). Rien n'a été modifié." >&2; exit 1; }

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
regler REZI_PORT_CIBLE 443                  # le port 8081 pointe désormais sur le serveur HTTPS du conteneur
# anciennes adresses de photos (http://IP:8081/…) réécrites à la volée en « /… », sans toucher la base
ancienne=$(grep '^PUBLIC_BASE_URL=' .env | cut -d= -f2- | awk '{print $1}' || true)
case "$ancienne" in http://*) ;; *) ancienne="http://$IP:$PORT" ;; esac
regler REZI_ANCIENNE_ORIGINE "${ancienne%/}"
regler PUBLIC_BASE_URL "https://$IP:$PORT"   # nouvelles photos
regler APP_URL "https://$IP:$PORT"           # liens des e-mails et retours de paiement

# 4) Redémarrage (le service « certificats » renouvelle ensuite tout seul)
if ! { $DC up -d --force-recreate frontend backend && $DC up -d certificats; }; then
  echo "Échec du redémarrage : remise de l'ancien .env." >&2
  cp "$ENV_AVANT" .env; $DC up -d --force-recreate frontend backend || true; exit 1
fi
docker ps --format '{{.Names}}' | grep -q '^rezi_taches$' && $DC up -d --force-recreate taches || true
sleep 5
code=$(curl -s -o /dev/null -w '%{http_code}' --resolve "$IP:$PORT:127.0.0.1" "https://$IP:$PORT/" || true)
redir=$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' "http://127.0.0.1:$PORT/" || true)
echo "Contrôle https://$IP:$PORT/ : HTTP $code · http:// → $redir"
if [ "$code" != 200 ]; then
  echo "Réponse inattendue : remise de l'ancien .env (REZI repasse en http sur 8081)." >&2
  cp "$ENV_AVANT" .env; $DC up -d --force-recreate frontend backend || true; exit 1
fi
echo "Terminé : https://$IP:$PORT/ (site et espace agence) · https://$IP:$PORT/app/ (application)"
echo "L'application Android déjà installée parlait en http : installez la nouvelle version (elle utilise https)."
