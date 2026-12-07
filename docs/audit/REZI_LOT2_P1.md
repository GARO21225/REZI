# REZI — Lot 2 : fonctionnalités essentielles (P1)

> Suite du [lot 1](REZI_LOT1_CORRECTIONS_P0.md), même branche, **non déployé**. Références : [backlog](REZI_BACKLOG.md).

## Avant de déployer (en plus du lot 1)

- **Domaine** : `rezi.ink` n'existe plus. Le fichier `CNAME` (GitHub Pages) est retiré et le code n'a plus aucune valeur par défaut sur ce domaine. Deux conséquences **bloquantes** tant qu'aucun domaine n'est en place :
  1. **Emails** : Resend n'envoie qu'à partir d'un domaine vérifié (`RESEND_FROM`). Sans domaine, **aucun code d'inscription ni de réinitialisation ne part** : l'inscription est impossible en production (le site affiche « envoi impossible »). Solution provisoire, avec son risque : `ALLOW_REGISTER_WITHOUT_OTP=true` (comptes créés sans vérifier l'email).
  2. **HTTPS** : un certificat a besoin d'un nom de domaine. Sans lui, mots de passe et jetons circulent en clair sur `http://IP:8081`.
  → Recommandation : un nom de domaine (même bon marché), pointé vers le VPS ; il débloque l'email, HTTPS, les paiements (les opérateurs exigent des adresses de retour HTTPS) et Firebase.
- **Migrations** 007, 008, 009 : ajouts uniquement (colonnes, tables, index). La 008 **copie** les anciennes notes laissées sur les réservations dans la table `avis` (les colonnes d'origine restent) et recalcule la note moyenne de chaque résidence.
- **Nouvelle variable** : `TRUST_PROXY_HEADERS=true` (déjà dans `docker-compose.yml`) pour que la limitation des tentatives voie l'adresse réelle des visiteurs derrière nginx.

## Ce qui a changé

| Backlog | Changement |
|---|---|
| Dépendances | python-jose → PyJWT ; FastAPI 0.165, starlette 1.10, python-multipart 0.0.34, python-dotenv 1.2.4 ; Pillow et aiofiles (inutilisés) retirés. **pip-audit : 0 vulnérabilité**, désormais bloquant en CI. |
| P1-01 | Limitation des tentatives stockée en base : connexion (10 échecs par compte, 50 par adresse IP en 15 min), demandes de code (5/h), saisies de code, publication d'annonces (20/jour). |
| P1-02 | Révocation des sessions : changer ou réinitialiser son mot de passe déconnecte les autres appareils ; `POST /api/auth/logout-all`. Les sessions ouvertes avant le déploiement restent valides. (Jetons courts + renouvellement : reporté, il faudrait réécrire tous les appels réseau de Flutter.) |
| P1-06 | Réservations : dates futures, 1 à 365 nuits, nombre de personnes ≥ 1 et ≤ capacité, pas de réservation de sa propre annonce, **aucune double réservation même simultanée** (verrou), transitions de statut contrôlées, annulation par le client avant l'arrivée (`POST /api/reservations/{id}/annuler`). Avis : uniquement après un séjour terminé, un par séjour, note 1 à 5, un seul système (table `avis`). |
| P1-07 | Routes appelées par les clients et absentes : `/api/favoris`, `/api/residences/{id}/avis`, `/api/paiements/{id}/statut`, `/api/users/demande-proprietaire` (+ validation admin). |
| P1-08 | App Flutter alignée sur l'API : prix, photos, type, note, montant, conversations, messages, calendrier, messagerie temps réel, publication d'annonce (adresse géolocalisée), paiement (opérateurs réellement ouverts, sinon message clair). Tests de contrat API ↔ Dart (`flutter test`) en CI. |
| P1-09 | Site web : aucune donnée inventée sans `?demo=1` (annonces, avis, conversations, utilisateurs, notifications) ; si l'API ne répond pas : « Service momentanément indisponible ». Panneau admin réel (comptes, demandes propriétaire, retrait d'annonce, statistiques). |
| P1-14 | Notifications réelles sur les événements (réservation, statut, paiement, avis, décision admin) : cloche du site (bureau et mobile), WebSocket en direct, push FCM si configuré. |
| P1-15 | Messagerie : contrôle d'appartenance sur chaque événement, taille limitée, fermeture propre sur erreur, conversation validée, présence limitée aux contacts. |
| P1-16 | Routes sans attente réseau en synchrone (plus d'accès base bloquant la boucle). |
| P1-17 | Annonce avec historique archivée (retirée de la recherche) au lieu d'être supprimée. |
| — | Recherche : filtre `rayon_km` appliqué (calcul côté API en attendant PostGIS). |

## Vérifications

| Vérification | Résultat |
|---|---|
| `pytest` sur PostgreSQL 16 | ✅ 67 tests (dont migrations sur 3 états de base, double réservation concurrente, WebSocket) |
| `flutter analyze` + `flutter test` (Flutter 3.50.2) | ✅ 0 erreur, 5 tests de contrat |
| Chromium : panneau admin réel, API coupée sans données inventées, `?demo=1` | ✅ |
| Chromium (Pixel 7) : notification reçue en direct par le propriétaire et visible dans la cloche | ✅ |
| CI GitHub (backend, Flutter, site) | ✅ sur chaque commit |

## Restant (P1-12 et au-delà)

- **P1-12 HTTPS** : bloqué par l'absence de domaine (voir plus haut).
- Jetons courts avec renouvellement, schémas Pydantic de réponse sur toutes les routes (contrat aujourd'hui garanti par les tests).
- Puis P2 : PostGIS, montants en entiers / multi-devises, journal d'audit, administration complète, environnements de test.
