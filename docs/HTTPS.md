# REZI — HTTPS

## Activation (une commande, sur le serveur)

```bash
cd /opt/stacks/REZI && bash scripts/activer-https.sh
```

Ce que fait le script :

1. vérifie que les ports 80 et 443 du serveur sont libres (serveur partagé) — sinon il s'arrête sans rien changer ;
2. sauvegarde `.env` dans `backups/env-avant-https-…` ;
3. publie le port 80 (vérification Let's Encrypt) et demande un **certificat Let's Encrypt pour l'adresse IP**
   (gratuit ; profil `shortlived`, obligatoire pour une IP : valable 6 jours) ;
4. en cas d'échec : remet `.env` et nginx exactement comme avant ;
5. en cas de succès : `APP_URL` et `PUBLIC_BASE_URL` passent en `https://IP`, nginx sert le port 443,
   le service `certificats` (certbot 5.10, Apache-2.0) renouvelle tout seul à mi-vie, nginx recharge toutes les 6 h.

Après activation :

| Adresse | Comportement |
|---|---|
| `https://IP/` | site public ; `/pro/` espace pro ; `/app/` application |
| `http://IP/` | renvoi vers `https://` |
| `http://IP:8081/` | inchangé (liens déjà partagés, supervision, application Android déjà installée) |

Les anciennes photos enregistrées avec une adresse `http://IP:8081/uploads/…` sont réécrites à la volée en
`/uploads/…` par nginx sur le serveur HTTPS (`REZI_ANCIENNE_ORIGINE`), **sans modifier la base**.

`COMPOSE_FILE` (dans `.env`) inclut désormais `docker-compose.https.yml` : `update.sh` et toutes les commandes
`docker compose` habituelles le prennent en compte. Avec Activepieces, ajouter son fichier à la même liste :
`COMPOSE_FILE=docker-compose.yml:docker-compose.https.yml:docker-compose.automatisation.yml`.

## Désactiver

Retirer `:docker-compose.https.yml` de `COMPOSE_FILE` dans `.env` (ou remettre la sauvegarde de `.env`),
puis `docker compose up -d --remove-orphans`.

## Avec un nom de domaine (plus tard)

Même mécanisme : `certbot certonly --webroot -w /var/www/acme -d mon-domaine.ci --cert-name rezi` (certificat de
90 jours), puis `APP_URL` / `PUBLIC_BASE_URL` sur le domaine. Rien d'autre à changer dans nginx.
