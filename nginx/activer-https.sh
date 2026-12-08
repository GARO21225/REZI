#!/bin/sh
# Lancé par l'image nginx avant son démarrage (/docker-entrypoint.d/).
# - certificat présent → active le serveur HTTPS ;
# - recharge nginx toutes les 6 h pour prendre le certificat renouvelé (validité 6 jours,
#   renouvelé tous les 3 jours environ par le service « certificats »), sans coupure.
CERT=/etc/nginx/certificats/live/rezi/fullchain.pem
if [ -f "$CERT" ]; then
  cp /etc/nginx/rezi/https.conf.modele /etc/nginx/conf.d/https.conf
  mkdir -p /etc/nginx/rezi-genere
  : > /etc/nginx/rezi-genere/origine.conf
  if [ -n "${REZI_ANCIENNE_ORIGINE:-}" ]; then
    printf "sub_filter_types application/json;\nsub_filter_once off;\nsub_filter '%s/' '/';\n" \
      "${REZI_ANCIENNE_ORIGINE%/}" > /etc/nginx/rezi-genere/origine.conf
  fi
  echo "REZI : HTTPS activé"
  ( while sleep 21600; do nginx -s reload 2>/dev/null; done ) &
else
  [ -f /etc/nginx/conf.d/https.conf ] && mv /etc/nginx/conf.d/https.conf /etc/nginx/https.conf.inactif
  echo "REZI : pas de certificat, HTTPS inactif (scripts/activer-https.sh)"
fi
