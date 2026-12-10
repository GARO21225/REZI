# REZI — Lot 1 : corrections P0

> Branche `claude/confident-hypatia-9dlrqf`, décembre 2026. Rien n'a été déployé : ces changements prennent effet au prochain `scripts/update.sh` (ou `docker compose up -d --build`) sur le VPS.
> Références : [audit](REZI_AUDIT_TECHNIQUE.md) · [sécurité](REZI_SECURITE.md) · [backlog](REZI_BACKLOG.md)

## ⚠️ À faire AVANT de déployer ce lot

1. **Révoquer l'ancienne clé Resend** (elle reste dans l'historique Git public) et en créer une nouvelle.
2. Sur le VPS, compléter le fichier `.env` à la racine du projet (modèle : [`.env.example`](../../.env.example)) :
   - `SECRET_KEY` : **obligatoire**. Si elle est vide, le backend refuse désormais de démarrer. Générer : `openssl rand -hex 32`. Changer cette clé déconnecte tous les utilisateurs (ils se reconnectent normalement).
   - `RESEND_API_KEY` : la nouvelle clé. Sans elle, aucun email ne part ; l'inscription et « mot de passe oublié » répondent alors « envoi impossible, réessayez plus tard » au lieu d'attendre un code qui n'arrivera jamais.
   - `PAYMENT_MODE` : laisser `disabled` tant qu'aucun compte marchand n'a été essayé. Les clients voient « Paiement en ligne indisponible ».
3. Faire une sauvegarde (le nouveau `backup/backup.sh` fonctionne avec Docker) avant la mise à jour : la migration 006 modifie le schéma (ajouts uniquement).

## Ce qui a changé

| P0 | Problème | Correction | Fichiers |
|---|---|---|---|
| P0-01 / P0-05 | Clé Resend en dur ; `SECRET_KEY` par défaut connue ; réglages dispersés | `backend/config.py` : toute la configuration vient de l'environnement, aucun secret par défaut ; en production, refus de démarrer si `SECRET_KEY` est vide ou connue, ou si `PAYMENT_MODE=simulation`. Journalisation sans clé ni adresse email complète. | `config.py`, `main.py`, `database.py`, `alembic/env.py`, `services/email_service.py`, `docker-compose.yml`, `.env.example` |
| P0-03 | Paiements : initiation en 500, webhooks ouverts, simulation qui confirme, bouton « Simuler confirmation » | Erreur corrigée. Trois modes (`disabled` / `simulation` / `live`). Webhooks : 403 tant que l'opérateur n'est pas configuré ; Wave : signature HMAC `Wave-Signature` + horodatage ; Orange : `notif_token` remis à l'initiation ; MTN : statut toujours relu chez MTN. Montant vérifié, statut définitif jamais modifié (rejeu sans effet). Paiement simulé marqué `simule` et jamais confirmé hors simulation. Nouvelles routes `GET /api/paiements/operateurs` et `GET /api/paiements/{id}/statut`. Site web : plus de bouton de simulation ni de faux succès hors ligne. Le remboursement est seulement *enregistré* (message explicite : à faire chez l'opérateur). | `routers/paiements.py`, `services/mobile_money.py`, `models/paiement.py`, `index.html` |
| P0-04 | Hash du mot de passe renvoyé ; XSS stockée | `GET /api/users/me` renvoie la même fiche que `/api/auth/me`. Site web : toutes les données JSON (API et services cartographiques) et les messages WebSocket sont nettoyés à l'entrée (`nettoyerDonnees`), plus une fonction `esc()` pour les saisies locales. | `routers/users.py`, `index.html` |
| P0-06 | OTP contournable, faible, en mémoire avec le mot de passe en clair ; reset immédiat | Codes en base (table `codes_verification`) : générateur cryptographique, empreinte HMAC, expiration, 5 essais, usage unique, mot de passe déjà haché. `/register` sans code refusé en production (`ALLOW_REGISTER_WITHOUT_OTP`). Mot de passe oublié en deux étapes : `/forgot-password` envoie un code (mot de passe inchangé), `/reset-password` le change. Réponse identique que le compte existe ou non. Connexion Google/Apple : email vérifié et fournisseur Google/Apple exigés. `change-password` accepte JSON (Flutter) et formulaire (web). Clients : plus de repli vers l'inscription sans code ; écran « code + nouveau mot de passe » (web et Flutter). | `routers/auth.py`, `models/verification.py`, `index.html`, `flutter_app/lib/…` |
| P0-07 | nginx servait toute la racine du dépôt sous `/legacy/` | Seuls `index.html`, `manifest.json`, `sw.js` sont montés ; tout chemin commençant par un point est refusé. En plus : WebSocket transmis (`/api/messages/ws/`), taille d'envoi 12 Mo, en-têtes de sécurité. | `docker-compose.yml`, `nginx.conf` |
| P0-08 | Migrations ≠ modèles | Migration `006_reconciliation` **additive et idempotente** : amène une base créée par Alembic **ou** par `create_all` au schéma des modèles, sans supprimer de données (conversions sans perte, contraintes posées seulement si les données les respectent). `create_all` retiré de `main.py` : Alembic est la seule source du schéma ; `env.py` importe tous les modèles. | `alembic/versions/006_reconciliation.py`, `models/*`, `main.py`, `alembic/env.py` |
| P0-09 | Sauvegardes inopérantes, restauration destructive automatique | `backup.sh` passe par les conteneurs (base + volume des fichiers), relit chaque archive, garde 30 jours + la 1re de chaque mois. `restore.sh` restaure dans une base **neuve** et ne bascule que sur confirmation (`RESTAURER`), en conservant l'ancienne base. `update.sh` ne restaure plus rien automatiquement. `setup.sh` corrigé (dépôt, `.env.example`, surveillance). | `backup/*.sh`, `scripts/*.sh` |
| — | Fichiers téléversés : extension seule | Contenu vérifié (signature du format), 10 Mo max, `X-Content-Type-Options: nosniff` et CSP sur `/uploads/`. | `routers/auth.py` (`save_file`), `main.py` |
| — | CORS `*` avec identifiants | Origines configurables (`CORS_ORIGINS`), jamais de requêtes « avec identifiants ». Documentation `/docs` coupée en production. | `main.py`, `config.py` |

## Vérifications effectuées

| Vérification | Résultat |
|---|---|
| `pytest` sur PostgreSQL 16 : 37 tests (auth, paiements, migrations, fichiers, configuration) | ✅ 37/37 |
| Migration 006 sur base neuve, base « Alembic 005 » avec données, base « create_all » avec données, rejeu | ✅ 0 écart avec les modèles, données conservées |
| Site web dans Chromium avec annonces piégées (`<img onerror>`, `');…//`, `\`) | ✅ aucun script exécuté, aucune erreur JS, textes lisibles |
| Parcours de paiement du site (simulation locale) | ✅ opérateurs listés, « Paiement de TEST » affiché, confirmation venant du serveur |
| nginx (`nginx -t` + requêtes réelles) | ✅ `/legacy/.env` et `/legacy/.git/HEAD` → 404 |
| `backup.sh` puis `restore.sh` / `--basculer` (Docker imité, PostgreSQL réel) | ✅ archive relue, restauration dans une base neuve, ancienne base conservée |
| Flutter 3.50.2 : `flutter analyze` + `flutter build web` | ✅ 0 erreur (17 avis de dépréciation déjà présents), compilation réussie |

**Non vérifié** : le déploiement sur le VPS (non autorisé ici), les intégrations Orange / MTN / Wave avec de vrais comptes, les écrans Flutter en fonctionnement (compilés et analysés, pas manipulés).

## Compatibilité et effets visibles

- **Inscription** : nécessite un email réellement reçu (plus de création de compte sans code en production).
- **Mot de passe oublié** : l'utilisateur reçoit un code, plus un mot de passe temporaire.
- **Paiement** : fermé par défaut en production (message clair) ; aucune réservation n'est plus confirmée sans paiement vérifié.
- **Photos** : les anciennes URL restent valides ; les nouvelles utilisent `PUBLIC_BASE_URL`.
- **Variable supprimée** : `ORANGE_MONEY_TOKEN` (remplacée par `ORANGE_AUTHORIZATION_HEADER`, jeton OAuth obtenu automatiquement).
- **CI** : `.github/workflows/ci.yml` lance les tests backend sur PostGIS, l'analyse Flutter et un contrôle de syntaxe du site.

## Reste à faire (lots suivants)

P1 du [backlog](REZI_BACKLOG.md) : limitation de débit, jetons courts + refresh, schémas Pydantic, alignement complet de Flutter (modèle `Residence`, favoris, avis, paiement), suppression des données de démonstration du site, HTTPS.
