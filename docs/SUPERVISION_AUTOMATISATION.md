# REZI — Supervision (Uptime Kuma) et automatisation (Activepieces)

| Outil | Licence | Rôle | Où |
|---|---|---|---|
| Uptime Kuma 2 (`louislam/uptime-kuma:2-slim`) | MIT | Surveille le site, l'API, les tâches de fond, la base, Valkey ; prévient en cas de panne | `docker-compose.yml` (service `supervision`), port `127.0.0.1:3001` |
| Activepieces 0.94 (édition communautaire) | MIT (hors dossiers `ee/`, inactifs sans clé payante) | Automatisations sans code (relances, envois, intégrations) | `docker-compose.automatisation.yml`, **facultatif**, port `127.0.0.1:8090` |

n8n a été écarté : sa licence « Sustainable Use » n'est pas open source et restreint l'usage commercial.

## Pourquoi les interfaces ne sont pas publiques

Le premier visiteur de l'interface Uptime Kuma ou Activepieces en devient l'administrateur. Les deux
ports sont donc liés à `127.0.0.1` (le serveur lui-même) : on y accède par un **tunnel SSH**, depuis son
ordinateur, sans rien ouvrir sur Internet.

Dans PowerShell (laisser la fenêtre ouverte pendant l'utilisation) :

```powershell
ssh -N -L 3001:localhost:3001 -L 8090:localhost:8090 deploy@204.168.229.74
```

Puis, dans le navigateur de l'ordinateur : `http://localhost:3001` (supervision) et `http://localhost:8090`
(automatisation). À la première ouverture, créer le compte administrateur avec un mot de passe solide.

## Uptime Kuma : moniteurs à créer

Les conteneurs se joignent par leur nom (même réseau Docker) :

| Nom | Type | Adresse / réglage | Ce qui est vérifié |
|---|---|---|---|
| Site public | HTTP(s) | `http://frontend/` | nginx et le site |
| API | HTTP(s) – mot-clé | `http://backend:8000/ready`, mot-clé `ok` | API + base joignable + dernière migration |
| Vitrine Luxury 360 | HTTP(s) | `http://frontend/pro/luxe/1` | application React (le reste de /pro/ renvoie vers le site) |
| Base de données | TCP | `db`, port `5432` | PostgreSQL |
| Valkey | TCP | `valkey`, port `6379` | file des tâches |
| Tâches de fond | **Push**, intervalle 1 200 s | copier l'URL donnée, en remplaçant l'hôte par `supervision:3001` | les rappels de loyers et relances CRM tournent vraiment |

Pour le moniteur **Push** : ajouter dans `.env`
`SUPERVISION_PUSH_URL=http://supervision:3001/api/push/<clé donnée par Uptime Kuma>`, puis
`docker compose up -d taches`. Après chaque passage, le conteneur `taches` envoie « up » (ou « down »
avec le nom de la tâche en échec) ; sans battement pendant 20 minutes, Uptime Kuma alerte.

Notifications : Paramètres → Notifications (e-mail SMTP, Telegram, WhatsApp via un fournisseur, etc.).

## Activepieces : activation (facultative)

1. **Espace disque** : `df -h /` doit laisser au moins 5 Go libres après l'installation (~2 Go d'images).
   Le cache de construction Docker peut être libéré sans toucher aux données : `docker builder prune -f`
   (il sera reconstitué aux prochaines constructions, un peu plus lentes).
2. **Clés** (dans `/opt/stacks/REZI/.env`, jamais dans le dépôt) :
   ```bash
   printf 'AP_ENCRYPTION_KEY=%s\nAP_JWT_SECRET=%s\nAP_POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 16)" "$(openssl rand -hex 32)" "$(openssl rand -hex 24)" >> .env
   ```
   Conserver une copie de `.env` hors du serveur : sans `AP_ENCRYPTION_KEY`, les connexions enregistrées
   dans Activepieces sont illisibles.
3. **Démarrage** :
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.automatisation.yml up -d
   ```
4. **Mises à jour suivantes** : toujours avec les deux fichiers (`-f docker-compose.yml -f docker-compose.automatisation.yml`),
   sinon Activepieces n'est simplement pas touché.

Activepieces a sa propre base (`ap-db`) et sa propre file (`ap-valkey`) : il ne lit ni n'écrit dans la base
de REZI. Il dialogue avec REZI par l'API (`http://backend:8000/api/...`) ou par des webhooks.
