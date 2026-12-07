# REZI — Audit technique complet

> Audit réalisé le 07/12/2026 sur `main` @ `c8bdb9c` (238 commits, dernier : « Google/Apple sign-in buttons on login screen », 21/08/2026).
> Méthode : lecture intégrale du code (backend, Flutter, `index.html`, déploiement), **exécution réelle** du backend (Python 3.11, mêmes versions que `requirements.txt`) sur deux bases PostgreSQL 16 jetables, l'une construite par les migrations Alembic (comme en production), l'autre par `Base.metadata.create_all`. Aucun accès au serveur de production, aux DNS ni aux données réelles.
>
> Documents liés : [cartographie fonctionnelle](REZI_CARTOGRAPHIE_FONCTIONNELLE.md) · [matrice API](REZI_API_MAPPING.md) · [sécurité](REZI_SECURITE.md) · [backlog priorisé](REZI_BACKLOG.md)

---

## 1. Synthèse exécutive

REZI est aujourd'hui **un prototype de réservation de résidences** (type Booking.com local), pas encore une plateforme immobilière. Le socle est petit (~2 700 lignes de backend Python, ~3 000 lignes de Flutter, un `index.html` monolithique de 10 000 lignes) et peut être conservé, à condition de le stabiliser d'abord.

| Constat | Gravité |
|---|---|
| Une **clé API Resend réelle** est écrite en dur dans le code (`backend/services/email_service.py`) et présente dans l'historique Git d'un dépôt public. | P0 |
| **N'importe qui peut confirmer un paiement** : les webhooks Orange / MTN / Wave n'ont aucune authentification ; la référence à fournir est renvoyée à l'utilisateur lui-même. | P0 |
| `POST /api/paiements/initier` plante **systématiquement** (500, `NameError: StatutReservation`). Aucun paiement ne peut aboutir. | P0 |
| Le schéma créé par les migrations Alembic **ne correspond pas aux modèles** : sur une base construite par Alembic, la création d'une résidence échoue (500, colonne `updated_at` absente) ; `paiements` n'a pas 12 de ses colonnes, `reservations` 4. | P0 |
| `GET /api/users/me` renvoie le **hash du mot de passe**, le jeton FCM et les URL des pièces d'identité. | P0 |
| **XSS stockée** : le titre d'une résidence (saisi par n'importe quel compte) est injecté tel quel dans le HTML de tous les visiteurs ; le JWT est dans `localStorage` → vol de session. | P0 |
| L'OTP d'inscription se **contourne** (`POST /api/auth/register` crée le compte sans code ; les deux clients y basculent automatiquement en cas d'erreur). | P0 |
| `forgot-password` **change immédiatement le mot de passe** de n'importe quel email, sans confirmation → n'importe qui peut bloquer n'importe quel compte. | P0 |
| `docker-compose.yml` monte **toute la racine du dépôt** dans nginx, servie sous `/legacy/` (dont `.git/` et un éventuel `.env` contenant `DB_PASSWORD`, `SECRET_KEY`, clés de paiement). **Non vérifié sur le serveur** (aucun accès). | P0 à vérifier |
| L'app **Flutter, servie à la racine du site**, lit des champs qui n'existent pas dans l'API (`prix`, `type`, `photos`, `note`…) : prix à 0, aucune photo ; 9 appels sur 22 visent des routes inexistantes ou envoient de mauvais champs. | P1 |
| Le site web retombe sur des **données inventées** (résidences, avis, réservations, utilisateurs, notifications « démo ») dès que l'API ne répond pas ; le **panneau admin est entièrement factice** ; un bouton « ✓ Simuler confirmation (démo) » affiche « Paiement confirmé » + facture **même quand l'API est connectée**. | P0/P1 |
| **Sauvegardes** : `backup.sh` vise `localhost:5432` (port non publié par Docker) et `/opt/rezi/uploads` (les fichiers sont dans un volume Docker nommé) → très probablement **aucune sauvegarde réelle**. `update.sh` lance automatiquement une restauration qui **supprime la base** si une migration échoue. | P0 |
| Pas de HTTPS dans la configuration (HTTP sur IP brute `:8081`), pas de tests automatisés, pas de CI. | P1 |

**Verdict** : conserver le backend FastAPI, le modèle `Residence`/`Reservation`, la messagerie et l'app Flutter comme base ; **ne rien construire de nouveau (CRM, transactions, 3D…) avant d'avoir traité les P0 et réconcilié le schéma de base de données.**

---

## 2. Inventaire du dépôt

```
REZI/
├── index.html (476 Ko, 10 071 l.)   SPA web historique (Leaflet, Firebase compat, i18n fr/en/…)
├── sw.js, manifest.json             PWA de la SPA racine
├── frontend/                        manifest + sw.js en double, paiement.html (composant orphelin)
├── capacitor.config.ts, package.json  wrapper Capacitor « PCR ou Loger » (webDir=frontend → pas d'index.html)
├── backend/                         FastAPI
│   ├── main.py, database.py
│   ├── models/   user (+Favori), residence, reservation (+Avis), paiement, message (Conversation, Message)
│   ├── routers/  auth, users, residences, reservations, paiements, messages (REST + WebSocket), notifications
│   ├── services/ email_service (Resend), mobile_money (OM/MTN/Wave/Moov), firebase_notifications (FCM)
│   └── alembic/  001 → 005
├── flutter_app/                     app Flutter (web + mobile), 13 écrans, servie à la racine du site
├── docker-compose.yml, nginx.conf   déploiement VPS (db PostGIS, backend, flutter_app, nginx)
├── backup/                          backup.sh, restore.sh, docker-compose.standby.yml
├── scripts/                         setup.sh, update.sh
└── docs/                            BUILD_MOBILE, DEPLOIEMENT_PRODUCTION, BACKUP_STRATEGY, FIREBASE_SETUP
```

Volumes réels : backend 2 700 lignes, Flutter ~3 000, `index.html` 10 071. **Aucun test, aucune CI** (`.github/` absent). Le README décrit encore « PCR ou Loger » et annonce des fonctions absentes (PostGIS `ST_DWithin`, pièces justificatives obligatoires).

### Stack réelle vs stack annoncée

| Élément | Annoncé (README / docs) | Réel (code) |
|---|---|---|
| Géospatial | PostGIS, GeoAlchemy2, `ST_DWithin` | Image `postgis/postgis` utilisée, mais **aucune colonne géométrique** : `latitude`/`longitude` en `Float`, distance calculée en Python, `rayon_km` **ignoré** |
| Auth | JWT 24 h | JWT **7 jours**, sans refresh ni révocation, `python-jose` (peu maintenu) |
| Pièces justificatives | Obligatoires | Champs en base, **aucun endpoint d'upload**, `documents_verified` jamais utilisé |
| Paiement | Mobile Money | Simulation (dev) ou appels incomplets (prod) ; init toujours en 500 |
| Notifications | Push FCM | Service présent, **jamais appelé** par les événements métier ; Firebase non configuré côté serveur |
| Interface | SPA HTML | 2 interfaces concurrentes : Flutter (racine `/`) et `index.html` (`/legacy/`), plus un wrapper Capacitor vide |

---

## 3. Backend

### 3.1 Architecture

- `main.py` appelle `Base.metadata.create_all()` **en plus** de `alembic upgrade head` (Dockerfile et compose) : deux sources de vérité pour le schéma. `create_all` n'ajoute jamais de colonne à une table existante, il masque donc les migrations manquantes en développement et les révèle en production.
- Pas de couche service / schéma : sérialisation manuelle (`*_to_dict`), formulaires `Form(...)` pour la plupart des écritures, quelques modèles Pydantic ponctuels, **aucun `response_model`**.
- Dépendances `async def` qui utilisent une session SQLAlchemy **synchrone** (`get_current_user`, la plupart des routes auth/paiements) : chaque requête bloque la boucle d'événements.
- État en mémoire de processus : `OTP_STORE`, `RESET_STORE`, gestionnaire WebSocket → perdu au redémarrage, incompatible avec plusieurs workers.
- Configuration éparpillée (`os.getenv` dans 6 fichiers) avec **valeurs par défaut dangereuses** (`SECRET_KEY`, IP de production, clé Resend, `ENV=development` par défaut dans `mobile_money.py` alors que compose met `production`).

### 3.2 Modèles et base de données

Tables : `users`, `favoris`, `residences`, `reservations`, `avis`, `paiements`, `conversations`, `messages`.

**Dérive migrations ↔ modèles (mesurée avec `alembic.autogenerate.compare_metadata` sur une base migrée à `005_avis`)** :

| Table | Écart |
|---|---|
| `paiements` | 12 colonnes du modèle absentes (`usager_id`, `montant_total`, `numero_telephone`, `reference_interne`, `reference_externe`, `statut`… en enum), 2 colonnes de migration inconnues du modèle (`telephone`, `reference`) |
| `reservations` | `message`, `note`, `commentaire`, `updated_at` absents ; `date_debut`/`date_fin` en `DATE` (migration) vs `DateTime` (modèle) ; nullabilité différente |
| `residences` | `updated_at` absent → **toute création de résidence en 500** (vérifié) ; FK `proprietaire_id → users` présente en base, absente du modèle |
| `users` | contrainte unique / index sur `email` différents |
| index | `ix_messages_conv`, `ix_avis_*`, `ix_favoris_user` présents en base mais pas déclarés dans les modèles |

Conséquences :
1. **L'état réel de la base de production est inconnu** : si elle a été créée par Alembic, création de résidence, réservation (colonne `message`) et paiement sont en 500 ; si elle a été créée par `create_all`, `alembic upgrade head` échoue sur `001` (table `users` existante) et le conteneur backend ne démarre pas (`alembic upgrade head && uvicorn`)… sauf si un `alembic stamp` a été fait à la main. **À vérifier sur le serveur avant toute migration.**
2. `alembic/env.py` n'importe pas `models.message` : un futur `alembic revision --autogenerate` proposera de **supprimer `conversations` et `messages`** (migration destructive involontaire).

Autres points :
- Montants en `Float` (doivent être des entiers FCFA / `Numeric`), devise implicite.
- Aucune contrainte métier : pas d'unicité `(user_id, residence_id)` sur `favoris`, pas d'unicité d'avis par réservation, pas de contrainte d'exclusion sur les chevauchements de réservations (double réservation possible en concurrence), `nb_personnes` négatif accepté (vérifié).
- Deux systèmes d'avis concurrents : `reservations.note/commentaire` et table `avis`, chacun recalculant `residences.note_moyenne` différemment.
- `Avis` n'a pas de `relationship("User")` : `GET /api/reservations/residences/{id}/avis` plante dès qu'un avis existe (vérifié, 500).
- Suppression de résidence = `DELETE` physique (perte d'historique, 500 si des réservations la référencent).

### 3.3 Paiements (`routers/paiements.py`, `services/mobile_money.py`)

| Point | Constat |
|---|---|
| Initiation | `StatutReservation` n'est défini nulle part → **500 à chaque appel** (vérifié). |
| Webhooks | `/webhook/orange`, `/webhook/mtn`, `/webhook/wave` : aucune signature, aucun secret, aucune vérification du montant ; un simple POST avec la référence (renvoyée au client) confirme paiement et réservation. |
| Mode simulation | Piloté par `ENV` avec défaut `development` : hors compose, `verifier` renvoie **toujours « confirmé »**. Une simulation peut donc confirmer une réservation réelle. |
| Orange Money | Devise `OUV` (devise de bac à sable Orange), pas d'obtention du jeton OAuth, `merchant_key` lu sans contrôle. **Non fonctionnel en production en l'état.** |
| MTN MoMo | Utilise la clé d'API comme jeton Bearer (le flux réel exige un jeton obtenu via `/collection/token/`) ; environnement `sandbox` par défaut. |
| Wave | Appel `checkout/sessions` plausible, mais pas de vérification de signature webhook (`Wave-Signature`). |
| Moov | Non implémenté (simulation uniquement). |
| Remboursement | Bascule de statut en base, aucun appel opérateur. |
| Idempotence | Aucune : deux initiations concurrentes créent deux paiements ; webhooks rejouables. |
| Clients | Le web attend `data.id` (l'API renvoie `paiement_id`) et interroge `GET /paiements/{id}/statut` (inexistant) ; Flutter n'envoie ni opérateur ni numéro (422). |

**Aucun paiement réel n'a pu fonctionner avec ce code.** Rien ne permet d'affirmer qu'un compte marchand Orange/MTN/Wave est configuré.

### 3.4 Messagerie (`routers/messages.py`)

- REST correct pour l'appartenance aux conversations (lecture des messages protégée, vérifié).
- WebSocket : jeton en paramètre d'URL (journalisé par les proxys), événements `typing` et `read` **sans contrôle d'appartenance** (un utilisateur peut marquer lus les messages de n'importe quelle conversation), session DB ouverte pendant toute la connexion.
- `nginx.conf` ne transmet pas l'`Upgrade` WebSocket sur `/api/` → **temps réel très probablement inopérant derrière nginx**.
- Flutter ouvre `/ws/{conversationId}` au lieu de `/ws/{userId}` (refus 4001) et n'envoie pas `type: "message"` (message ignoré).
- `POST /conversations` : pas de vérification de l'existence du destinataire (500), conversation avec soi-même acceptée, uniquement 2 participants, `residence_titre` texte libre (pas de lien).
- Pas de pièces jointes, pas de recherche, pas de notification push au destinataire hors ligne.

### 3.5 Notifications

`firebase_notifications.py` est propre mais **n'est appelé que par `/notifications/test` et `/broadcast`**. Aucune réservation, message, paiement ou avis ne déclenche de notification. Sans `serviceAccountKey.json`, les envois renvoient `{"status":"simulated"}`. Le broadcast tronque silencieusement à 500 jetons. Flutter envoie `{"token": …}` au lieu de `{"fcm_token": …}` (422).

### 3.6 Fichiers téléversés

- Validation par **extension seulement** (`jpg, jpeg, png, pdf, webp`), aucun contrôle de contenu, aucune limite de taille côté API (nginx limitera à 1 Mo par défaut → photos de smartphone refusées en 413).
- Tout `uploads/` est **public** (`StaticFiles`), y compris `uploads/documents` prévu pour les pièces d'identité ; pas d'en-tête `X-Content-Type-Options: nosniff`.
- URL absolues construites avec l'IP de production en dur (`PUBLIC_BASE_URL` par défaut `http://204.168.229.74:8081`).

---

## 4. Clients

### 4.1 Flutter (`flutter_app/`) — interface servie à la racine du site

- Écrans : splash, onboarding, login, inscription OTP, accueil carte + liste, détail, favoris, réservations, messages, chat, profil, mot de passe, espace propriétaire.
- **Le modèle `Residence` Dart ne lit pas les champs de l'API** : `type`≠`type_logement`, `prix`≠`prix_par_nuit`, `photos`≠`photo_facade_url`/`photos_supplementaires`, `note`≠`note_moyenne` → prix 0, pas de photo, pas de type.
- Même problème pour `Reservation` (`montant` vs `prix_total`), `Conversation` (`autre_utilisateur` vs objet `other_user`), `ChatMessage` (`expediteur_id` vs `sender_id`), `dates-reservees` (liste d'objets `{debut, fin}` lue comme liste de dates → exception).
- 9 appels sur 22 en échec (détail dans la [matrice API](REZI_API_MAPPING.md)).
- `firebase_options.dart` contient des valeurs fictives : les boutons Google / Apple (dernier commit) **ne peuvent pas fonctionner**.
- URL d'API figée en `http://204.168.229.74:8081/api` (HTTP clair : mots de passe et jetons en clair sur le réseau).
- Pas d'adaptation tablette, pas de mode hors ligne, pas de tests. **Non compilé pendant l'audit** (pas de SDK Flutter dans l'environnement) → À TESTER.

### 4.2 Site web historique (`index.html`, servi sous `/legacy/`, et probablement sur GitHub Pages via `CNAME` = `rezi.ink`)

- Fichier unique de 10 000 lignes (CSS + HTML + JS), 137 `innerHTML` avec interpolation **sans échappement** → XSS stockée (titre, adresse, description de résidence, messages, avis).
- **Données inventées** utilisées en repli : `DEMOS` (résidences), `RESERVATIONS_DEMO`, `AVIS_DEMO`, `USERS_DEMO`, `NOTIFS_DEMO`. Le panneau admin n'affiche que `USERS_DEMO` ; « supprimer » une résidence ne la retire que du navigateur.
- Bouton « Simuler confirmation (démo) » toujours visible dans l'écran de paiement → « Paiement confirmé », référence, facture WhatsApp, sans aucun paiement.
- Appels vers des routes absentes (`/favoris`, `/residences/{id}/avis`, `/users/demande-proprietaire`, `/paiements/{id}/statut`) → bascule silencieuse sur les données de démo.
- Dépendances CDN externes (unpkg, cdnjs, gstatic, Google Fonts) ; clé web Firebase présente (publique par nature, à restreindre par domaine dans la console Google Cloud).
- Points forts réutilisables : carte Leaflet avec clusters, itinéraires OSRM, recherche Photon/Nominatim, i18n, facture/partage WhatsApp.

### 4.3 Capacitor

`capacitor.config.ts` pointe `webDir: 'frontend'`, dossier qui ne contient **pas** d'`index.html` → l'app native générée serait vide. Nom/identifiant « PCR ou Loger » / `ci.pcr.ouloger`. Doublon avec Flutter : **à abandonner au profit de Flutter** (à confirmer).

---

## 5. Déploiement et infrastructure

| Élément | Constat |
|---|---|
| `docker-compose.yml` | `frontend` monte `./` (tout le dépôt) dans nginx ; `/legacy/` sert donc `.git/`, `backend/`, `backup/`, `docker-compose.yml` et le `.env` lu par compose. **À vérifier immédiatement sur le serveur** (je ne l'ai pas fait : aucune autorisation d'accès à la production). |
| HTTPS | Absent : port `8081` en HTTP sur IP brute. `CALLBACK_BASE_URL`/`APP_URL` en `http://IP`. Géolocalisation navigateur et `wss://` impossibles. |
| nginx | Pas d'en-têtes WebSocket, pas de `client_max_body_size`, pas d'en-têtes de sécurité, pas de cache statique. |
| Secrets | `SECRET_KEY: ${SECRET_KEY}` : si `.env` manque, la valeur est vide → `os.getenv` renvoie `""` (pas le défaut) → **JWT signés avec une clé vide**. À vérifier. |
| Backend image | `gdal` installé sans usage, exécution en root, `CMD` dupliqué par compose. Un seul processus uvicorn (cohérent avec l'état en mémoire, mais pas de montée en charge). |
| Flutter image | Build avec `API_BASE_URL` en dur (IP, HTTP). |
| Logs | `print()` partout, aucune rotation côté Docker (`logging` non configuré dans compose). |
| Monitoring | Cron `curl localhost:8000/health` alors que le port 8000 n'est pas publié ; `systemctl restart rezi` vise une unité inexistante. |
| Sauvegardes | `backup.sh` : `pg_dump -h localhost:5432` (port non publié), `/opt/rezi/uploads` (volume Docker nommé ailleurs), mot de passe par défaut `password`. **Probablement aucune sauvegarde exploitable** — à vérifier (`ls /opt/rezi/backups/db`). |
| Restauration | `restore.sh` fait `DROP DATABASE` **avant** de vérifier l'archive ; `update.sh` déclenche `restore.sh --latest` automatiquement si une migration échoue → perte des données depuis la dernière sauvegarde (voire de tout si la sauvegarde est vide). |
| `setup.sh` | Clone `VOTRE_USERNAME/rezi`, copie un `backend/.env.example` inexistant (échec avec `set -e`). |
| Standby | `docker-compose.standby.yml` avec mots de passe par défaut (`password`, `replpass`, `changez-moi`). |
| Environnements | Un seul (production). Pas de staging, pas de CI/CD. |

---

## 6. Ce qui peut être conservé

| À garder | Pourquoi |
|---|---|
| FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL/PostGIS | Conforme à la cible, code lisible |
| Modèles `User`, `Residence`, `Reservation`, `Conversation`, `Message`, `Favori` | Socle du futur modèle (Residence → `Property`/`Unit` par transition) |
| Détection de conflit de réservation, contrôle d'accès REST de la messagerie, contrôle propriétaire sur résidences | Logique correcte, à compléter |
| `firebase_notifications.py` | Bien structuré, à brancher sur les événements |
| Gabarits d'emails | Réutilisables (après retrait de la clé) |
| App Flutter (navigation, thème, écrans) | Base mobile/tablette, après alignement des modèles |
| Carte Leaflet / OSRM / Photon de `index.html` | À porter dans la future app web |

## 7. Ce qui doit être retiré ou remplacé (avec justification)

| Élément | Action proposée |
|---|---|
| Clé Resend en dur | Révoquer chez Resend, retirer du code, variable d'environnement obligatoire |
| `POST /api/auth/register` sans OTP | Désactiver en production (garder derrière un drapeau de config pour le dev) |
| Bouton « Simuler confirmation » et données `*_DEMO` en repli | Retirer de la production (ne jamais montrer de fausses données à de vrais utilisateurs) ; garder un mode démo explicite activé seulement en local |
| `Base.metadata.create_all` dans `main.py` | Retirer après la migration de réconciliation : Alembic seule source de vérité |
| Wrapper Capacitor | Abandonner (Flutter couvre mobile/tablette) — à confirmer |
| Double système d'avis | Garder la table `avis`, migrer `reservations.note/commentaire` vers elle (sans perte) |

Rien n'est supprimé dans ce lot : ce document ne fait que proposer. Voir le [backlog](REZI_BACKLOG.md) pour l'ordre et les autorisations nécessaires.
