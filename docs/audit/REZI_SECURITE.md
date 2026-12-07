# REZI — Audit de sécurité

> `main` @ `c8bdb9c`, 07/12/2026. Les valeurs secrètes ne sont **jamais** reproduites ici.
> « Vérifié » = reproduit en local sur le backend exécuté (aucun test contre la production).

## 0. Actions immédiates (à faire par le propriétaire du dépôt, hors code)

1. **Révoquer la clé API Resend** présente dans `backend/services/email_service.py` (valeur par défaut de `RESEND_API_KEY`, préfixe `re_Dm5…`), en créer une nouvelle et la mettre uniquement dans le `.env` du serveur. Elle figure dans 5 versions de l'historique Git : la retirer du code ne suffit pas, le dépôt étant public. Réécrire l'historique est possible mais facultatif une fois la clé révoquée.
2. **Vérifier sur le serveur** (je ne l'ai pas fait, faute d'autorisation) :
   - `curl -s -o /dev/null -w '%{http_code}' http://<serveur>:8081/legacy/.env` et `/legacy/.git/config` → doivent répondre 404/403. Si 200 : changer **tous** les secrets du `.env` (`DB_PASSWORD`, `SECRET_KEY`, clés de paiement).
   - `docker compose exec backend printenv SECRET_KEY | wc -c` → doit être > 32. Une valeur vide signifie des JWT signés avec une clé vide, falsifiables par n'importe qui.
3. **Restreindre la clé web Firebase** (`index.html`, préfixe `AIzaSyAk…`, projet `rezi-ci`) aux domaines autorisés dans Google Cloud Console. Cette clé est publique par conception (ce n'est pas une fuite), mais sans restriction elle peut être réutilisée ailleurs.

## 1. Constats

| # | Gravité | Constat | Preuve / emplacement | Impact | Correction |
|---|---|---|---|---|---|
| S1 | **P0** | Clé Resend réelle en dur + journalisation de son préfixe | `email_service.py` l.5, l.20 | Envoi d'emails au nom de `rezi.ink` (hameçonnage), coût | Révocation + variable obligatoire, plus de `print` |
| S2 | **P0** | Webhooks de paiement non authentifiés | `paiements.py` l.173-228 ; vérifié : `POST /webhook/wave` → 200 | Un client confirme sa propre réservation sans payer (sa référence lui est renvoyée) | Vérification de signature par opérateur (HMAC Wave, jeton de notification Orange, revérification serveur-à-serveur MTN), contrôle du montant et de la devise, idempotence, liste d'IP si fournie |
| S3 | **P0** | La simulation peut confirmer un paiement : `ENV` absent ⇒ `development` ⇒ `verifier` renvoie « confirmé » | `mobile_money.py` l.48, 202-204 | Réservations confirmées sans argent | Mode simulation seulement si `PAYMENT_MODE=simulation` explicite **et** `ENV != production` ; refus de démarrer sinon |
| S4 | **P0** | Bouton « ✓ Simuler confirmation (démo) » toujours affiché, produit « Paiement confirmé » + référence + facture | `index.html` l.8105, `simulerConfirmation()` | Faux reçus présentables à un propriétaire | Retirer de la production |
| S5 | **P0** | Hash du mot de passe, jeton FCM, URL des pièces d'identité renvoyés par `GET /api/users/me` | `users.py` l.9-11 ; vérifié | Fuite de données sensibles (XSS ⇒ attaque hors ligne du hash) | Schéma de réponse explicite (`UserOut`) |
| S6 | **P0** | XSS stockée : titres, descriptions, avis, messages, réponses insérés via `innerHTML` sans échappement ; tout compte peut publier une résidence | `index.html` l.3850, 4544, 5760, 9458, 9878… ; vérifié : titre `<img src=x onerror=…>` accepté et renvoyé tel quel | Exécution de script chez tous les visiteurs, vol du JWT stocké dans `localStorage` | Échappement systématique (fonction `esc()` / `textContent`), CSP, validation de longueur côté API |
| S7 | **P0** | Contournement de l'OTP : `POST /api/auth/register` crée un compte actif sans vérification ; les clients y basculent automatiquement | `auth.py` l.143 ; `register_screen.dart` l.43 ; vérifié | Comptes avec emails d'autrui, spam | Désactiver en production ; supprimer le repli côté clients |
| S8 | **P0** | `forgot-password` remplace le mot de passe immédiatement, sans lien de confirmation | `auth.py` l.235-245 ; vérifié | Blocage de n'importe quel compte connaissant l'email ; mot de passe envoyé en clair par email | Jeton de réinitialisation à usage unique (haché en base, 30 min), le mot de passe ne change qu'à la validation |
| S9 | **P0** | `docker-compose` monte la racine du dépôt (`./`) dans nginx, servie sous `/legacy/` | `docker-compose.yml` l.56, `nginx.conf` l.11-14 | Exposition probable de `.git/`, du code et du `.env` de compose | Servir un dossier dédié (`web/`), `location ~ /\. { deny all; }` — **à vérifier sur le serveur** |
| S10 | **P0** | `SECRET_KEY` : valeur par défaut connue dans le code ; si `.env` manque, compose passe une chaîne vide (acceptée) | `auth.py` l.16, `docker-compose.yml` l.21 | Falsification de jetons (rôle admin) | Refus de démarrer si clé absente ou < 32 octets |
| S11 | **P0** | Restauration destructive automatique : `update.sh` appelle `restore.sh --latest` (qui fait `DROP DATABASE` avant de vérifier l'archive) dès qu'une migration échoue | `scripts/update.sh`, `backup/restore.sh` l.65 | Perte de données réelles (sauvegardes probablement vides, cf. audit § 5) | Plus aucune restauration automatique ; restauration dans une base temporaire puis bascule manuelle |
| S12 | P1 | OTP : `random` (non cryptographique), 6 chiffres, sans limite d'essais, stocké en mémoire avec le **mot de passe en clair** | `auth.py` l.27, 100-105 ; vérifié | Force brute (10⁶ combinaisons en 10 min sans limitation) | `secrets`, 5 essais max, stockage en base (code haché, mot de passe déjà haché) |
| S13 | P1 | Aucune limitation de débit (login, OTP, forgot-password, inscription) | vérifié : 30 échecs → aucun 429 | Force brute, envoi massif d'emails | Limiteur (Valkey ou table PostgreSQL) par IP + par compte |
| S14 | P1 | CORS `allow_origins=["*"]` + `allow_credentials=True` : l'origine est réfléchie | `main.py` l.23-29 ; vérifié avec `Origin: https://evil.com` | Aujourd'hui limité (jeton en en-tête, pas en cookie) mais dangereux dès qu'un cookie sera utilisé | Liste blanche par environnement |
| S15 | P1 | Pas de HTTPS : API, jetons et mots de passe en clair (`http://IP:8081`), y compris dans l'app Flutter | `docker-compose.yml`, `flutter_app/Dockerfile`, `api_service.dart` l.14 | Interception sur réseaux publics / mobiles | Domaine + Caddy ou nginx/Certbot, HSTS ; clients en `https://` |
| S16 | P1 | Connexion sociale : `email_verified` non contrôlé ; rattachement automatique par email à un compte existant | `auth.py` l.179-212 | Prise de compte si un fournisseur Firebase délivre un email non vérifié | Exiger `email_verified`, n'autoriser que Google/Apple, journaliser les rattachements |
| S17 | P1 | JWT valable 7 jours, sans révocation ; changer ou réinitialiser le mot de passe ne déconnecte pas les autres appareils ; jeton dans `localStorage` | `auth.py` l.18 | Session volée utilisable 7 jours | Accès 15–30 min + refresh révocable en base ; version de jeton par utilisateur |
| S18 | P1 | WebSocket : jeton dans l'URL (journaux), `typing` et `read` sans contrôle d'appartenance | `messages.py` l.56-115 | Marquer lus les messages d'autrui, sonder des conversations | Premier message d'authentification ou sous-protocole ; contrôle d'appartenance sur chaque événement |
| S19 | P1 | Fichiers : extension seule, pas de taille max, tout `uploads/` public (y compris `documents/`), pas de `nosniff` | `auth.py` l.39-48, `main.py` l.34 ; vérifié | Hébergement de contenus arbitraires, futures pièces d'identité publiques | Contrôle du type réel (signature), taille max, ré-encodage des images, documents privés servis par URL signée après contrôle d'accès |
| S20 | P1 | Énumération des comptes (`Un compte existe déjà avec cet email`) | `auth.py` l.95, 151 | Constitution de listes d'utilisateurs | Message neutre + limitation |
| S21 | P1 | Aucune vérification d'autorisation sur les transitions de réservation (le propriétaire peut marquer « terminée » une réservation future, ce qui rend l'avis « vérifié ») ; avis illimités | `reservations.py` l.88-103, 151-173 | Faux avis « vérifiés » | Machine à états + 1 avis par séjour terminé (date passée) |
| S22 | P1 | Montants en `float`, pas de contrôle du montant reçu dans les webhooks, pas d'idempotence | `models/paiement.py`, `paiements.py` | Écarts comptables, double encaissement | Entiers FCFA (`Numeric(14,0)`), clé d'idempotence, unicité `reference_externe` |
| S23 | P2 | `/docs` et `/openapi.json` publics en production | vérifié en local | Cartographie facilitée pour un attaquant | Désactiver ou protéger en production |
| S24 | P2 | Mots de passe : 6 caractères minimum, tronqués silencieusement à 72 octets (bcrypt) | `auth.py` l.30-31, 97 | Mots de passe faibles | 10 caractères min, refus > 72 octets ou pré-hachage, liste de mots de passe compromis |
| S25 | P2 | Journaux : `print()` d'adresses email et de réponses Resend, pas de journal d'audit des actions sensibles | `email_service.py` | Données personnelles dans les journaux, aucune traçabilité | `logging` structuré, masquage, table `audit_log` |
| S26 | P2 | Fichiers standby / docs avec mots de passe par défaut (`password`, `replpass`, `changez-moi`) | `backup/docker-compose.standby.yml` | Déploiement par copier-coller avec secrets faibles | Pas de valeur par défaut pour un secret |
| S27 | P2 | Conteneur backend en root, `gdal` inutile, dépendances non auditées (`python-jose` peu maintenu) | `backend/Dockerfile`, `requirements.txt` | Surface d'attaque | Utilisateur non root, `PyJWT`, `pip-audit` en CI |
| S28 | P2 | Pas d'en-têtes de sécurité (CSP, HSTS, X-Frame-Options, Referrer-Policy) | `nginx.conf` | XSS / clickjacking facilités | Bloc d'en-têtes nginx |
| S29 | P3 | Dépendances CDN sans `integrity` (unpkg, cdnjs, gstatic) | `index.html` | Compromission d'un CDN | Paquets locaux ou SRI |

## 2. Données personnelles et financières

- **Données collectées** : nom, prénom, email, téléphone, mot de passe (haché bcrypt — correct), jeton FCM, numéro Mobile Money, historique de réservations et messages. Champs prévus pour pièce d'identité et justificatif de domicile (non utilisés).
- **Aucune donnée bancaire** (carte) n'est stockée : bon point, à conserver (laisser les opérateurs porter les données de paiement).
- **Manques** : pas de politique de conservation, pas d'export / suppression de compte (droit d'accès et d'effacement, loi ivoirienne n° 2013-450 sur les données personnelles et autorité ARTCI), pas de chiffrement des futurs documents d'identité, pas de séparation des documents sensibles (bucket privé).

## 3. Points corrects (à conserver)

- bcrypt pour les mots de passe, comparaison sûre.
- Contrôle de propriétaire sur modification / suppression des résidences et sur les transitions de réservation.
- Contrôle d'appartenance sur la lecture des messages (REST) et sur l'envoi via WebSocket.
- `initier` / `verifier` filtrent bien sur l'utilisateur courant.
- Requêtes SQL via l'ORM (pas d'injection SQL relevée ; la seule f-string SQL est interne à la migration `003`).

## 4. Configuration de production cible (résumé)

| Paramètre | Valeur cible |
|---|---|
| `ENV` | `production` obligatoire, refus de démarrer si secrets manquants |
| `SECRET_KEY` | ≥ 32 octets aléatoires, rotation possible (liste de clés) |
| `PAYMENT_MODE` | `live` ; `simulation` interdit si `ENV=production` |
| `CORS_ORIGINS` | domaines REZI uniquement |
| `ALLOW_REGISTER_WITHOUT_OTP` | `false` |
| `DOCS_ENABLED` | `false` |
| Secrets (Resend, opérateurs, FCM) | `.env` hors dépôt (permissions 600) ou gestionnaire de secrets |
| TLS | HTTPS obligatoire, HSTS, redirection 80→443 |
