# REZI — Fond de carte auto-hébergé

## Le problème

Les cartes affichaient des tuiles de services extérieurs : CARTO (site public), OpenStreetMap.org
(espace pro). Ces services sont gratuits pour un usage léger, mais leurs conditions limitent l'usage
par une application (CARTO : clé et contrat pour un usage commercial ; OpenStreetMap.org : interdit
l'usage intensif et peut bloquer). REZI n'avait donc pas de fond de carte à lui.

## La solution (open source, sans clé, sans abonnement)

| Élément | Licence | Rôle |
|---|---|---|
| Construction quotidienne Protomaps (données OpenStreetMap) | ODbL (attribution affichée sur la carte) | les données de la carte |
| `go-pmtiles` (image Docker `protomaps/go-pmtiles`) | BSD-3 | découpe la Côte d'Ivoire dans un seul fichier `.pmtiles` |
| `protomaps-leaflet` | BSD-3 | dessine ce fichier dans la carte Leaflet du site public (thèmes nuit / jour) |
| `pmtiles` + `@protomaps/basemaps` | BSD-3 | même chose dans la carte MapLibre de l'espace pro |
| Polices Noto + pictogrammes (`protomaps/basemaps-assets`) | OFL | étiquettes (noms de rues, quartiers) de l'espace pro |

Le fichier est servi par notre nginx sous `/tuiles/` (lectures par morceaux : le navigateur ne
télécharge que la zone affichée). Aucune requête ne part vers un fournisseur de cartes.

**Transition** : tant que le fichier n'est pas installé, les cartes gardent les tuiles d'avant
(CARTO / OpenStreetMap) — rien ne casse pendant la mise à jour.

## Installation sur le serveur

```bash
cd /opt/stacks/REZI
bash scripts/fond-de-carte.sh
docker compose up -d frontend     # une seule fois : monte le dossier tuiles/ dans nginx
```

- Taille attendue : quelques centaines de Mo (Côte d'Ivoire jusqu'au niveau 15, rues et bâtiments).
  Le script refuse de démarrer s'il reste moins de 2 Go libres.
- Ne touche à aucune donnée de REZI : il écrit seulement dans `tuiles/` (ignoré par git).
- Mise à jour de la carte (nouvelles rues) : relancer le script, par exemple une fois par trimestre.
  Le fichier est remplacé d'un coup, sans coupure.

## Reste à faire

- L'application Flutter (`/app/`) affiche encore une petite carte CARTO dans la fiche d'un logement ;
  la passer au même fichier demande un module Flutter supplémentaire (lecture des tuiles vectorielles).
