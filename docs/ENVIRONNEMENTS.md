# REZI — Environnements et exploitation

| Environnement | Où | Lancement | Base / fichiers | Particularités |
|---|---|---|---|---|
| **Développement** | poste du développeur | `cd backend && uvicorn main:app --reload` (PostgreSQL + PostGIS local) | base locale | `ENV=development` : paiements simulés, inscription sans code possible, `/docs` ouvert |
| **Test (staging)** | même VPS, port **8082** | `docker compose -p rezi-staging -f docker-compose.yml -f docker-compose.staging.yml --env-file .env.staging up -d --build` | volumes séparés `rezi-staging_*` | `ENV=staging` ; secrets différents de la production ; à utiliser pour essayer chaque mise à jour (et les comptes de test des opérateurs) avant la production |
| **Production** | VPS, port **8081** | `bash scripts/update.sh` | volumes `rezi_*` | `ENV=production` : refuse de démarrer si `SECRET_KEY` manque ou si les paiements sont simulés ; `/docs` fermé ; journaux JSON |

## Contrôles de santé

- `GET /health` : le processus répond (vivacité).
- `GET /ready` : base joignable **et** dernière migration appliquée — utilisé par le `healthcheck` Docker du backend (`docker compose ps` affiche `healthy`).

## Supervision et automatisation

Uptime Kuma (service `supervision`) et Activepieces (fichier `docker-compose.automatisation.yml`, facultatif) : accès par tunnel SSH, moniteurs à créer, activation — voir [SUPERVISION_AUTOMATISATION.md](SUPERVISION_AUTOMATISATION.md).

## nginx (port 8081)

Les conteneurs sont retrouvés par le DNS interne de Docker à chaque requête (`resolver 127.0.0.11`) : reconstruire `backend`, `web` ou `flutter_app` ne demande plus de redémarrer `frontend` (avant : erreur 502 jusqu'au redémarrage de nginx). Après une modification de `nginx.conf` : `docker compose restart frontend`.

## Tâches de fond (Celery + Valkey)

- Conteneur `taches` (même image que le backend) : `celery worker -B`, rappels toutes les `PLANIFICATEUR_INTERVALLE` secondes (900 par défaut).
- File de messages : conteneur `valkey` (aucun port publié, données dans le volume `valkey`, 128 Mo maximum).
- État : `docker compose logs --tail=50 taches` (lignes « Planificateur : … » et « succeeded ») ; `docker compose exec taches celery -A taches inspect ping`.
- Si `taches` est arrêté, aucun rappel ne part, mais l'API fonctionne normalement ; les rappels manqués partent au redémarrage (chaque élément est daté en base, jamais envoyé deux fois).

## Journaux

- Une ligne JSON par requête (`rezi.acces`) : méthode, chemin **sans paramètres** (le jeton WebSocket y figure), statut, durée, IP, identifiant de requête (`X-Request-ID`, renvoyé au client).
- Lecture : `docker compose logs -f backend | jq 'select(.statut >= 500)'`.
- Rotation : 10 Mo × 5 fichiers par conteneur (`logging` dans `docker-compose.yml`).
- Les actions sensibles sont aussi dans la table `journal_audit` (écran admin / `GET /api/admin/journal`).

## Mise à jour et retour arrière

1. `bash scripts/update.sh` : sauvegarde, récupération du code, reconstruction, migrations (au démarrage du backend), attente de `healthy`.
2. En cas d'échec : rien n'est restauré automatiquement. Revenir au code précédent (`git checkout <commit> && docker compose up -d --build`) ; les migrations sont additives et restent compatibles.
3. Restauration de données : `bash backup/restore.sh --latest` (base neuve, production intacte), puis `--basculer` après vérification (l'ancienne base est conservée).

## Après un incident (procédure de reprise)

1. `docker compose ps` / `docker compose logs --tail=200 backend` : identifier le service en défaut.
2. Base corrompue ou perdue : restaurer la dernière sauvegarde (`backup/restore.sh`), vérifier les comptes affichés, basculer.
3. Serveur perdu : nouveau VPS → `scripts/setup.sh`, copier `.env` (conservé hors du serveur), restaurer la sauvegarde distante (`BACKUP_REMOTE` / `S3_BUCKET`) et l'archive `uploads_*.tar.gz` dans le volume `uploads`.
4. Après tout incident de sécurité : changer `SECRET_KEY` (déconnecte tout le monde), les clés Resend / opérateurs, `DB_PASSWORD`.
