# REZI — HTTPS sur son propre port

Le serveur est partagé (ERP en https sur 8080, rzi-camp sur 5173, REZI en http sur 8081…). REZI prend donc
**son propre port HTTPS : 8443** (réglable avec `REZI_PORT_HTTPS`), et ne touche ni au 443 ni au 80.

## Activation (une commande, sur le serveur)

```bash
cd /opt/stacks/REZI && bash scripts/activer-https.sh
```

Résultat : `https://204.168.229.74:8443/` (site ; espace agence dans le compte), `/app/` (application), `/pro/luxe/<id>` (vitrine Luxury 360).
`http://204.168.229.74:8081/` continue de fonctionner.

## Le certificat

- **Let's Encrypt pour l'adresse IP** : gratuit, reconnu par tous les navigateurs et téléphones (aucun
  certificat à installer sur chaque appareil, contrairement au certificat « maison » de l'ERP).
- Valable 6 jours (règle de Let's Encrypt pour les adresses IP), renouvelé automatiquement à mi-vie par
  le service `certificats` (certbot 5.10, Apache-2.0) ; nginx recharge le nouveau certificat toutes les 6 h.
- **Seule contrainte** : Let's Encrypt vérifie une adresse IP uniquement sur le **port 80**. certbot
  l'ouvre quelques secondes pendant la vérification (tous les 3 jours environ) puis le libère. Si une autre
  application occupe le port 80, le script s'arrête sans rien changer.
- Pare-feu Hetzner (s'il est activé) : autoriser TCP 80 et 8443.
- Ce même certificat peut servir aux autres applications du serveur (même adresse IP, n'importe quel port).

## Ce que fait le script

1. vérifie que 8443 est libre et que le port 80 l'est pour la vérification ;
2. obtient le certificat — en cas d'échec, **rien n'est modifié** ;
3. sauvegarde `.env` (`backups/env-avant-https-…`), puis règle `COMPOSE_FILE`, `REZI_PORT_HTTPS`,
   `APP_URL` et `PUBLIC_BASE_URL` (`https://IP:8443`) ;
4. redémarre nginx et le backend, démarre le renouvellement automatique, contrôle la page d'accueil.

Les anciennes photos enregistrées en `http://IP:8081/uploads/…` sont réécrites à la volée en `/uploads/…`
par nginx sur le port HTTPS (`REZI_ANCIENNE_ORIGINE`), **sans modifier la base**.

`COMPOSE_FILE` (dans `.env`) inclut `docker-compose.https.yml` : `update.sh` et toutes les commandes
`docker compose` habituelles en tiennent compte. Avec Activepieces :
`COMPOSE_FILE=docker-compose.yml:docker-compose.https.yml:docker-compose.automatisation.yml`.

## Désactiver

Remettre la sauvegarde de `.env` (ou retirer `:docker-compose.https.yml` de `COMPOSE_FILE`), puis
`docker compose up -d --remove-orphans`.

## Avec un nom de domaine (plus tard)

Même dossier `certificats/`, `certbot certonly --standalone -d mon-domaine.ci --cert-name rezi --force-renewal`
(certificat de 90 jours), puis `APP_URL` / `PUBLIC_BASE_URL` sur le domaine.
