#!/usr/bin/env bash
# REZI — installe (ou met à jour) le fond de carte AUTO-HÉBERGÉ de la Côte d'Ivoire.
#
# Sans ce fichier, les cartes utilisent des tuiles de services extérieurs (CARTO sur le site public,
# OpenStreetMap sur l'espace pro), dont les conditions limitent l'usage par une application.
# Avec lui, plus aucune clé ni fournisseur : nginx sert /tuiles/cote-ivoire.pmtiles.
#
# Sources (open source, gratuites) :
#   - carte : construction quotidienne Protomaps (données © OpenStreetMap, licence ODbL),
#     découpée sur la Côte d'Ivoire par l'outil go-pmtiles (BSD-3) lancé dans Docker ;
#   - polices et pictogrammes des étiquettes : protomaps/basemaps-assets (polices Noto, licence OFL).
#
# Utilisation (dans /opt/stacks/REZI) :   bash scripts/fond-de-carte.sh
# Ne touche à aucune donnée de REZI : écrit seulement dans le dossier tuiles/ (fichier remplacé d'un coup).
set -euo pipefail
cd "$(dirname "$0")/.."

DEST=tuiles
BBOX="${BBOX:--8.70,4.15,-2.45,10.75}"   # Côte d'Ivoire (ouest,sud,est,nord)
ZMAX="${ZMAX:-15}"                        # 15 = rues et bâtiments ; au-delà, la carte agrandit le niveau 15
IMAGE=protomaps/go-pmtiles:v1.31.2
mkdir -p "$DEST"

libre_mo=$(df -Pm "$DEST" | awk 'NR==2{print $4}')
if [ "$libre_mo" -lt 2000 ]; then
  echo "Espace disque insuffisant : ${libre_mo} Mo libres, il en faut au moins 2000." >&2
  exit 1
fi

# 1) Dernière construction Protomaps disponible (elles sont gardées quelques jours)
SOURCE="${SOURCE:-}"
if [ -z "$SOURCE" ]; then
  for i in $(seq 0 10); do
    jour=$(date -u -d "-$i day" +%Y%m%d)
    if curl -sfI "https://build.protomaps.com/${jour}.pmtiles" >/dev/null; then
      SOURCE="https://build.protomaps.com/${jour}.pmtiles"; break
    fi
  done
fi
[ -n "$SOURCE" ] || { echo "Aucune construction Protomaps trouvée sur 10 jours." >&2; exit 1; }
echo "Source : $SOURCE"

# 2) Découpe de la Côte d'Ivoire (télécharge seulement les morceaux utiles, pas la planète)
rm -f "$DEST/cote-ivoire.tmp.pmtiles"
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/$DEST":/data "$IMAGE" \
  extract "$SOURCE" /data/cote-ivoire.tmp.pmtiles --bbox="$BBOX" --maxzoom="$ZMAX" --download-threads=4
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/$DEST":/data "$IMAGE" verify /data/cote-ivoire.tmp.pmtiles
mv -f "$DEST/cote-ivoire.tmp.pmtiles" "$DEST/cote-ivoire.pmtiles"

# 3) Polices et pictogrammes des étiquettes (une seule fois ; FORCER_POLICES=1 pour les reprendre)
if [ ! -d "$DEST/fonts/Noto Sans Regular" ] || [ "${FORCER_POLICES:-0}" = 1 ]; then
  tmp=$(mktemp -d)
  curl -sfL https://codeload.github.com/protomaps/basemaps-assets/tar.gz/refs/heads/main \
    | tar xz -C "$tmp" --wildcards \
        'basemaps-assets-main/fonts/Noto Sans Regular/*' \
        'basemaps-assets-main/fonts/Noto Sans Medium/*' \
        'basemaps-assets-main/fonts/Noto Sans Italic/*' \
        'basemaps-assets-main/fonts/OFL.txt' \
        'basemaps-assets-main/sprites/v4/*'
  rm -rf "$DEST/fonts" "$DEST/sprites"
  mv "$tmp/basemaps-assets-main/fonts" "$tmp/basemaps-assets-main/sprites" "$DEST/"
  rm -rf "$tmp"
fi

chmod -R a+rX "$DEST"
du -sh "$DEST/cote-ivoire.pmtiles" "$DEST/fonts" "$DEST/sprites"
echo "Fond de carte installé. Rechargez le site (aucun redémarrage nécessaire si le conteneur frontend a déjà le dossier tuiles/ monté)."
