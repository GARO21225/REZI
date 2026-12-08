# REZI — Backlog priorisé et plan d'action

> Issu de l'audit du 07/12/2026 (`main` @ `c8bdb9c`). P0 = critique (sécurité, perte de données, blocage) · P1 = essentiel · P2 = important · P3 = évolution avancée.
> 🔒 = nécessite votre autorisation explicite (production, données, action destructive ou compte externe).

> **Avancement** : lot 1 (P0 dans le code : P0-01, P0-03 à P0-09) réalisé sur la branche de travail, non déployé — détail et procédure dans [REZI_LOT1_CORRECTIONS_P0.md](REZI_LOT1_CORRECTIONS_P0.md). Restent à votre charge : révocation de la clé Resend (P0-01) et vérifications sur le serveur (P0-02).
> Lot 2 (P1 sauf HTTPS) réalisé, non déployé — [REZI_LOT2_P1.md](REZI_LOT2_P1.md). Bloquant : aucun nom de domaine depuis la disparition de rezi.ink (emails, HTTPS).
> Lot 3 (P2 complet + modules P3 : organisations, biens, CRM, transactions collaboratives, jumeau numérique, SIG, messagerie v2, REZI Web Pro et Luxury 360) réalisé, non déployé — [REZI_LOT3_P2_P3.md](REZI_LOT3_P2_P3.md).

## Plan en un coup d'œil

| Lot | Contenu | Prérequis | Durée indicative |
|---|---|---|---|
| **Lot 0 — Urgences hors code** | Révoquer la clé Resend, vérifier `/legacy/.env`, `SECRET_KEY`, état réel de la base et des sauvegardes | Accès serveur (vous) | ½ journée |
| **Lot 1 — P0 code** | Secrets, paiements verrouillés, fuites de données, XSS, OTP, reset, nginx, scripts de restauration | Lot 0 (état de la base) | 4–6 jours |
| **Lot 2 — Schéma et contrat** | Migration de réconciliation non destructive, Alembic seule source, schémas Pydantic, tests + CI | Lot 1 | 4–5 jours |
| **Lot 3 — Clients alignés** | Flutter et web branchés sur la vraie API, suppression des données factices en production | Lot 2 | 4–6 jours |
| **Lot 4 — Exploitation** | HTTPS, sauvegardes testées, monitoring, staging, CI/CD | Domaine + accès serveur | 3–4 jours |
| **Lot 5 — Fondations métier** | Organisation/Agence, Property/Unit (transition depuis Residence), PostGIS, multi-devises, audit log | Lots 1–4 | 2–3 semaines |
| **Lots 6+ — Modules** | CRM → Transactions collaboratives → GIS avancé → Luxury 360 / 3D → Digital Twin | Lot 5 | itératif |

Règle : aucun nouveau module métier tant que les lots 1 à 3 ne sont pas terminés et testés.

---

## P0 — Critique

### P0-01 🔒 Clé Resend exposée
- **Problème** : clé API réelle en dur, dépôt public, 5 versions dans l'historique.
- **Cause** : valeur par défaut de `os.getenv`.
- **Fichiers** : `backend/services/email_service.py`.
- **Solution** : (vous) révoquer et régénérer la clé ; (code) `RESEND_API_KEY` obligatoire en production, retrait des `print` de la clé et des emails.
- **Risques** : emails interrompus tant que la nouvelle clé n'est pas posée sur le serveur.
- **Dépendances** : P0-05 (configuration centralisée).
- **Tests** : démarrage refusé sans clé en `ENV=production` ; envoi simulé en test.

### P0-02 🔒 Vérifications sur le serveur de production (lecture seule)
- **Problème** : plusieurs risques ne peuvent être confirmés que sur le serveur : `/legacy/.env` et `/legacy/.git/` accessibles ? `SECRET_KEY` vide ? schéma réel de la base (créée par Alembic ou par `create_all`) ? sauvegardes réellement produites ?
- **Solution** : une série de commandes en lecture seule que je vous fournis (ou que j'exécute si vous m'y autorisez) : `curl` sur `/legacy/.env`, `docker compose exec db pg_dump --schema-only`, `select * from alembic_version`, `ls -la /opt/rezi/backups/db`.
- **Risques** : aucun (lecture). Si `.env` est exposé : rotation de tous les secrets.
- **Tests** : —

### P0-03 Paiements : fermer toutes les voies de confirmation frauduleuse
- **Problème** : webhooks sans authentification, simulation qui confirme, bouton « Simuler confirmation », `NameError` systématique.
- **Cause** : intégration de démonstration jamais terminée.
- **Fichiers** : `backend/routers/paiements.py`, `backend/services/mobile_money.py`, `backend/models/paiement.py`, `index.html` (l.8095-8150), `frontend/paiement.html`.
- **Solution** :
  1. Corriger `StatutReservation` (constantes de statut de réservation centralisées).
  2. Webhooks : **désactivés (403) tant qu'un secret de vérification n'est pas configuré** pour l'opérateur ; ensuite vérification de signature (Wave : HMAC `Wave-Signature` ; Orange : `notif_token` comparé à celui reçu à l'initiation ; MTN : revérification serveur-à-serveur du statut), contrôle montant + devise, idempotence (statut final immuable, unicité des références).
  3. Simulation possible uniquement si `PAYMENT_MODE=simulation` **et** `ENV!=production`, avec marquage `simulated=true` sur le paiement.
  4. Retirer le bouton de simulation du web en production.
  5. Un opérateur sans configuration complète est **refusé** (503 « opérateur indisponible ») au lieu d'appeler une API avec des clés vides.
- **Risques** : le paiement en ligne sera indisponible tant qu'aucun compte marchand n'est configuré — c'est le comportement honnête. Ne pas annoncer « paiement fonctionnel » avant un test réel avec l'opérateur.
- **Dépendances** : P0-08 (schéma `paiements`).
- **Tests** : webhook sans signature → 403 ; signature valide mais montant différent → refus ; webhook rejoué → aucune double confirmation ; `ENV=production` + `PAYMENT_MODE=simulation` → démarrage refusé.

### P0-04 Fuites de données et XSS
- **Problème** : `GET /users/me` renvoie le hash ; contenus utilisateurs injectés en HTML.
- **Fichiers** : `backend/routers/users.py`, `index.html` (≈ 137 `innerHTML`), `backend/routers/residences.py` (validation des longueurs).
- **Solution** : schéma `UserOut` ; fonction d'échappement unique appliquée à toute donnée issue de l'API dans `index.html` ; longueurs maximales côté API ; en-tête CSP (P1-11).
- **Risques** : régressions visuelles mineures dans le web (texte affiché littéralement).
- **Tests** : test API « aucun champ `hashed_password` dans aucune réponse » ; test navigateur (Playwright) avec un titre `<img onerror>` → non exécuté.

### P0-05 Configuration centralisée et secrets obligatoires
- **Problème** : `os.getenv` dispersés, valeurs par défaut dangereuses (`SECRET_KEY`, IP en dur, `ENV=development`).
- **Fichiers** : nouveau `backend/config.py` (pydantic-settings), `auth.py`, `email_service.py`, `mobile_money.py`, `firebase_notifications.py`, `database.py`, `alembic/env.py`, `docker-compose.yml`, nouveau `.env.example`.
- **Solution** : objet `Settings` unique ; en `ENV=production`, refus de démarrer si `SECRET_KEY` < 32 octets, `DATABASE_URL` absente, etc. ; suppression de l'IP en dur.
- **Risques** : 🔒 le prochain déploiement échouera si le `.env` du serveur est incomplet — c'est voulu ; liste des variables fournie dans `.env.example`.
- **Tests** : tests unitaires de `Settings` (valeurs manquantes, production).

### P0-06 OTP et réinitialisation de mot de passe
- **Problème** : `/register` contourne l'OTP ; `forgot-password` change le mot de passe sans confirmation ; OTP faible et en mémoire.
- **Fichiers** : `backend/routers/auth.py`, nouveau modèle `VerificationCode` (+ migration), `services/email_service.py`, `index.html` (registerDirect, reset), `flutter_app/lib/screens/register_screen.dart`, `password_screens.dart`, `api_service.dart`.
- **Solution** : codes en base (hachés, expiration, 5 essais), `secrets` ; `/register` désactivé si `ALLOW_REGISTER_WITHOUT_OTP=false` (défaut en production) ; reset en deux temps (`/forgot-password` envoie un code/lien, `/reset-password` valide et change) ; ancienne route conservée mais renvoyant le nouveau comportement (compatibilité des clients).
- **Risques** : les clients doivent gérer l'écran « saisir le code de réinitialisation ».
- **Tests** : OTP faux ×5 → blocage ; code expiré ; reset sans code → mot de passe inchangé.

### P0-07 🔒 Exposition du dépôt par nginx
- **Problème** : `./` monté dans nginx et servi sous `/legacy/`.
- **Fichiers** : `docker-compose.yml`, `nginx.conf`.
- **Solution** : ne monter que les fichiers web (`index.html`, `sw.js`, `manifest.json`, icônes) dans un dossier dédié ; `location ~ /\. { deny all; }`.
- **Risques** : 🔒 modification de l'infrastructure en production → à appliquer par vous ou avec votre accord.
- **Tests** : `curl /legacy/.env` et `/legacy/.git/HEAD` → 404 sur un environnement de test.

### P0-08 🔒 Réconcilier migrations et modèles (sans perte de données)
- **Problème** : dérive mesurée (12 colonnes manquantes dans `paiements`, 4 dans `reservations`, `updated_at` dans `residences`…) ; `env.py` n'importe pas `models.message` (un `--autogenerate` proposerait de supprimer `conversations` et `messages`) ; `create_all` masque les écarts.
- **Fichiers** : `backend/alembic/env.py`, nouvelle migration `006_reconciliation.py`, `backend/main.py`, modèles.
- **Solution** : migration **idempotente et additive uniquement** (`ADD COLUMN IF NOT EXISTS`, conversion `DATE→TIMESTAMP` sans perte, renommages `telephone→numero_telephone`, `reference→reference_interne` seulement si la colonne cible n'existe pas) ; aucune suppression de colonne ni de table ; `env.py` importe tous les modèles ; retrait de `create_all` ; test CI `alembic upgrade head` sur base vide **puis** comparaison modèles/base = 0 écart.
- **Risques** : 🔒 dépend de l'état réel de la base de production (P0-02). À tester d'abord sur une copie de la base de production restaurée hors production.
- **Tests** : migration sur base vide ; sur base « style create_all » ; sur copie de production ; `compare_metadata` vide.

### P0-09 🔒 Sauvegardes réelles et restauration non destructive
- **Problème** : `backup.sh` ne peut probablement pas joindre la base ni les fichiers ; `update.sh` restaure automatiquement en supprimant la base.
- **Fichiers** : `backup/backup.sh`, `backup/restore.sh`, `scripts/update.sh`, `scripts/setup.sh`, `docker-compose.yml`.
- **Solution** : `pg_dump` exécuté dans le conteneur `db` (`docker compose exec -T db pg_dump -Fc`), archive des fichiers depuis le volume `uploads`, contrôle `pg_restore --list` après chaque sauvegarde, rétention 30 jours + 1 par mois conservée, copie distante ; restauration **dans une base temporaire**, vérification, puis bascule manuelle ; suppression de la restauration automatique dans `update.sh` (arrêt + alerte à la place).
- **Risques** : 🔒 modification de la crontab du serveur.
- **Tests** : sauvegarde puis restauration sur la base jetable (déjà disponible dans l'environnement d'audit).

---

## P1 — Essentiel

| ID | Problème | Fichiers | Solution | Risques / dépendances | Tests |
|---|---|---|---|---|---|
| P1-01 | Aucune limitation de débit | `auth.py`, nouveau `security/ratelimit.py` | Limiteur par IP + identifiant (table PostgreSQL au départ, Valkey ensuite) sur login, OTP, reset, inscription, création d'annonce | P0-05 | 6ᵉ tentative → 429 |
| P1-02 | JWT 7 j sans révocation | `auth.py`, modèle `RefreshToken` | Accès 30 min + refresh en base révocable ; changement de mot de passe = révocation | clients à adapter (P1-08/09) | refresh révoqué → 401 |
| P1-03 | CORS ouvert | `main.py`, `config.py` | Liste blanche par environnement | P0-05 | origine inconnue → pas d'en-tête |
| P1-04 | Connexion sociale sans `email_verified` | `auth.py` | Exiger `email_verified`, fournisseurs autorisés | Firebase à configurer (🔒 votre compte) | jeton non vérifié → 401 |
| P1-05 | Schémas Pydantic absents | `backend/schemas/*.py`, tous les routers | `response_model` partout, entrées validées (dates futures, `nb_personnes ≥ 1`, longueurs) | P0-08 | contrat OpenAPI figé en test |
| P1-06 | Règles métier réservations / avis | `reservations.py`, `models/reservation.py` | Machine à états (en_attente → confirmée → en cours → terminée ; annulation par le locataire), contrainte d'exclusion PostgreSQL contre le chevauchement, avis uniques par séjour terminé, fusion des 2 systèmes d'avis (migration de `reservations.note` vers `avis`, sans suppression) | P0-08 | double réservation concurrente → 1 seule acceptée |
| P1-07 | Routes manquantes appelées par les clients | `users.py`, `residences.py`, `paiements.py` | `/favoris` → alias de `/users/favoris` (renvoyant des résidences), `/residences/{id}/avis`, `GET /paiements/{id}`, `POST /users/demande-proprietaire` (+ validation admin) | P1-05 | tests de contrat |
| P1-08 | Flutter désaligné (9 appels sur 22 en échec, champs mal lus) | `flutter_app/lib/models/*`, `services/api_service.dart`, écrans propriétaire, chat, paiement | Modèles alignés sur les schémas, écran de paiement (opérateur + numéro), WebSocket par utilisateur, formulaire de publication complet | P1-05, P1-07 | `flutter test` + test d'intégration contre l'API de test |
| P1-09 | Web : données inventées et admin factice | `index.html` | Plus aucun repli sur `DEMOS`/`*_DEMO` en production (message « service indisponible ») ; admin masqué tant que l'API admin n'existe pas ; textes trompeurs retirés (« SMS envoyé ») | P1-07 | Playwright : API coupée → aucune annonce fictive |
| P1-10 | Fichiers téléversés | `auth.py` (`save_file` → `services/storage.py`), `main.py` | Type réel vérifié, 10 Mo max, ré-encodage, noms aléatoires (déjà), dossier privé pour documents servis par endpoint contrôlé, `nosniff` | — | fichier texte renommé `.png` → 400 |
| P1-11 | nginx : WebSocket, taille, en-têtes | `nginx.conf` | `Upgrade`/`Connection` sur `/api/messages/ws/`, `client_max_body_size 12m`, en-têtes de sécurité, CSP | 🔒 déploiement | test WS derrière nginx en staging |
| P1-12 | 🔒 HTTPS | `docker-compose.yml`, `nginx.conf` | Nom de domaine (ex. `api.rezi.ink`), certificat Let's Encrypt (Caddy ou Certbot), HSTS ; clients en `https://` | DNS (vous) | SSL Labs, redirection 80→443 |
| P1-13 | Tests et CI | `backend/tests/`, `.github/workflows/ci.yml` | pytest sur PostgreSQL/PostGIS en service, `alembic upgrade` + comparaison, ruff, `pip-audit`, `flutter analyze`/`test` | — | CI verte obligatoire avant fusion |
| P1-14 | Notifications jamais déclenchées | `reservations.py`, `messages.py`, `paiements.py`, `services/notifications.py` | Service unique : notification en base (centre de notifications réel) + push FCM + email selon préférences, déclenché par les événements métier | Firebase (🔒 votre compte) | événement → notification créée |
| P1-15 | WebSocket : contrôle d'appartenance, jeton hors URL | `messages.py` | Authentification par premier message, contrôle sur `typing`/`read`, session DB par événement | — | `read` sur conversation étrangère → ignoré |
| P1-16 | Async/sync mélangés | dépendances `auth.py`, routers | Routes et dépendances DB en `def` (pool de threads), `async` réservé aux appels HTTP sortants | — | test de charge léger |
| P1-17 | Suppression physique des résidences | `residences.py`, modèle | Archivage (`archived_at`), suppression seulement sans historique | P0-08 | résidence avec réservations → archivée |

## P2 — Important

| ID | Sujet | Contenu |
|---|---|---|
| P2-01 | Montants et devises | `Numeric(14,0)` pour XOF, `Numeric(14,2)` pour EUR/USD, champ `devise` ISO 4217 partout, table de taux datés (affichage seulement, jamais de conversion silencieuse) |
| P2-02 | PostGIS | Colonne `geom geography(Point,4326)` + index GiST, remplie depuis `latitude/longitude` (colonnes conservées), recherche `ST_DWithin` pour `rayon_km`, export GeoJSON |
| P2-03 | Journal d'audit | Table `audit_log` (acteur, action, objet, avant/après, IP) alimentée par les actions sensibles (paiements, statuts, rôles, documents) |
| P2-04 | Administration réelle | API admin (utilisateurs, annonces, modération des avis, validation des propriétaires et documents, paiements) + écran web |
| P2-05 | Journalisation | `logging` structuré JSON, masquage des données personnelles, rotation Docker |
| P2-06 | Monitoring | `/health` + `/ready` (base), Uptime Kuma (MIT) ou équivalent, alertes disque/sauvegardes |
| P2-07 | Environnements | `docker-compose.override` dev, staging sur le même VPS (base séparée), déploiement par tag |
| P2-08 | Données personnelles | Export et suppression de compte (anonymisation), politique de conservation, mentions légales (loi ivoirienne 2013-450, ARTCI) |
| P2-09 | Nettoyage | Retrait de Capacitor (si confirmé), doublons `sw.js`/manifest, `gdal` inutile, `/docs` désactivé en production, README à jour (REZI, pas « PCR ou Loger ») |
| P2-10 | Intégrations de paiement réelles | Une par opérateur, derrière une interface commune `PaymentProvider` (initier, vérifier, valider le webhook, rembourser), testées en bac à sable **avec vos comptes marchands** (🔒) |

## P3 — Évolutions (vision REZI)

### Architecture cible : monolithe modulaire

```
backend/app/
  core/        config, sécurité, base de données, événements internes, audit
  modules/
    identity/      users, organisations, agences, agents, rôles et permissions
    listings/      residences (existant) → properties, units, médias, documents, mandats
    booking/       réservations courte durée (existant)
    rentals/       baux, loyers, quittances (gestion locative)
    crm/           clients, leads, opportunités, interactions, rendez-vous, visites
    deals/         offres, négociations, transactions collaboratives, workflow, tâches
    payments/      fournisseurs, paiements, factures
    messaging/     conversations multi-participants, pièces jointes, messages système
    notifications/ in-app, push, email, SMS
    gis/           parcelles, bâtiments, zones, imports GeoJSON/KML
    twin/          niveaux, espaces, équipements, interventions, modèles 3D
  api/v1/      routeurs par module (chemins actuels conservés)
```

Chaque module possède ses modèles, schémas, services et tests ; communication entre modules par services explicites ou événements internes, jamais par accès direct aux tables d'un autre module. Pas de microservices.

### Transition `Residence` → `Property`

1. Créer `Property` (bien), `Building`, `Floor`, `Unit` sans toucher à `residences`.
2. Ajouter `residences.property_id` / `unit_id` (nullable) ; migration de données qui crée un `Property` + `Unit` pour chaque résidence existante (aucune suppression).
3. Les réservations courte durée continuent de viser `residence_id` ; les nouveaux écrans utilisent `Property/Unit`.
4. Quand tous les clients sont migrés, `Residence` devient une vue / une « offre de location saisonnière » rattachée à une `Unit`.

Statuts commerciaux d'un bien : `brouillon, disponible_vente, disponible_location, location_saisonniere, sous_mandat, sous_offre, en_transaction, vendu, loue, indisponible` (un bien peut cumuler vente et location selon une règle configurable par organisation).

### Ordre des modules

| Ordre | Module | Livrable minimal vérifiable |
|---|---|---|
| 1 | Identité multi-organisation | Organisation / agence / agent, invitations, permissions par rôle |
| 2 | Biens (Property) + médias + documents + PostGIS | Fiche bien complète, carte, recherche géographique |
| 3 | CRM | Lead → qualification → visite → offre → client, tableau de bord à partir des données réelles |
| 4 | Transactions collaboratives | Dossier, participants (acheteur, vendeur, agence, notaire, géomètre, expert, banque), droits par rôle, étapes configurables, documents, messagerie liée, journal |
| 5 | Messagerie v2 | Groupes, pièces jointes, messages système, recherche ; visio Jitsi (Apache-2.0) en option |
| 6 | Gestion locative | Baux, échéancier, quittances, relances — ✅ lot 3 (`modules/location`, `services/planificateur.py`) |
| 7 | GIS avancé | Parcelles, zones, import/export GeoJSON/KML, analyses de proximité |
| 8 | REZI Luxury 360 | Pages premium, visites 360° (Pannellum ou Marzipano), modèles GLB (Three.js) fournis par des prestataires (aucune 3D générée à partir de photos présentée comme métrique) |
| 9 | Digital Twin | Bâtiment → niveaux → unités → équipements → interventions, relié aux données réelles |

### Interfaces cibles

| Expérience | Technologie proposée | Remarque |
|---|---|---|
| REZI Web (bureau, professionnels) | React + TypeScript + Vite, Tailwind CSS, composants shadcn/ui (Radix), MapLibre GL JS | Nouvelle application développée écran par écran ; `index.html` reste en ligne pendant la transition puis est retiré |
| REZI Mobile (clients, agents terrain) | Flutter (existant) | ✅ Lot 3 : « Mes dossiers » (clients) et « Espace professionnel » (agenda, comptes rendus, prospects) |
| REZI Tablette | Flutter, mises en page adaptatives dédiées (panneaux maître/détail, carte plein écran) | Même code, navigation différente selon la largeur |
| REZI Luxury 360 | Routes dédiées de l'app React (thème distinct), mêmes API | — |

### Licences à confirmer avant intégration (état connu, à revérifier au moment de l'ajout)

| Composant | Licence | Remarque |
|---|---|---|
| FastAPI, SQLAlchemy, Alembic, Pydantic | MIT | — |
| PostgreSQL / PostGIS | PostgreSQL / GPL-2.0 | GPL sans effet sur l'application (serveur séparé) |
| React, Vite, Tailwind, shadcn/ui, Three.js, Pannellum | MIT | — |
| MapLibre GL JS | BSD-3 | — |
| Marzipano, Jitsi Meet | Apache-2.0 | — |
| Flutter | BSD-3 | — |
| Valkey | BSD-3 | Préférable à Redis, dont les versions récentes sont sous licences RSAL/SSPL ou AGPL |
| Celery | BSD | — |
| n8n | Sustainable Use License | **Pas open source au sens OSI** : usage interne permis, intégration dans un produit commercial restreinte |
| Activepieces | MIT (édition communautaire) | Fonctions « enterprise » sous licence commerciale |
| Tuiles cartographiques | Selon fournisseur | Les serveurs publics OSM/OSRM/Photon/Nominatim ont des quotas : prévoir un hébergement ou un fournisseur pour la production |

---

## Décisions attendues de votre part

1. **Autorisez-vous le lot 1 (P0 code)** sur une branche, avec PR pour relecture, sans déploiement ?
2. **Lot 0** : pouvez-vous révoquer la clé Resend et lancer (ou me laisser lancer) les vérifications en lecture seule sur le serveur (P0-02) ?
3. **Interface de référence** : l'app Flutter (servie à la racine) est-elle la cible pour le web public, ou `index.html` ? (Mon conseil : Flutter pour mobile/tablette, nouvelle app React pour le web professionnel, `index.html` maintenu en transition.)
4. **Capacitor** : peut-on l'abandonner au profit de Flutter ?
5. **Paiements** : avez-vous des comptes marchands (Orange Money, MTN MoMo, Wave, Moov) ? Sans eux, le paiement restera désactivé — honnêtement affiché comme tel.
6. **Domaine et HTTPS** : quel domaine pour l'API (ex. `api.rezi.ink`) ? `rezi.ink` pointe-t-il vers GitHub Pages ou vers le VPS ?
