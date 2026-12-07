# REZI — Matrice des API

> `main` @ `c8bdb9c`. Préfixe commun : `/api`. « Auth » = jeton Bearer JWT requis. « Vérifié » = comportement observé en exécutant le backend (PostgreSQL 16 jetable).
> Aucun endpoint ne déclare de `response_model` : les réponses sont des dictionnaires construits à la main (ou un objet ORM brut pour `GET /users/me`).

## 1. Endpoints déclarés par FastAPI

### Authentification — `routers/auth.py`

| Méthode | Endpoint | Auth | Rôle | Données attendues | Interface | État |
|---|---|---|---|---|---|---|
| POST | `/auth/register/request-otp` | non | — | form : `email, mot_de_passe, nom, prenom, telephone?, role?` | Web, Flutter | PARTIEL (OTP en mémoire, pas de limite) |
| POST | `/auth/register/verify-otp` | non | — | form : `email, code` | Web, Flutter | PARTIEL |
| POST | `/auth/register` | non | — | form : idem sans OTP | Web, Flutter (repli) | DÉFECTUEUX (contourne l'OTP) |
| POST | `/auth/login` | non | — | form OAuth2 : `username, password` | Web, Flutter | FONCTIONNEL (pas de limite d'essais) |
| POST | `/auth/social-login` | non | — | form : `id_token` (Firebase) | Flutter | DÉFECTUEUX (Firebase non configuré) |
| GET | `/auth/me` | oui | tous | — | Web | FONCTIONNEL |
| PUT | `/auth/me` | oui | tous | form : `nom?, prenom?, telephone?` | Web | FONCTIONNEL |
| POST | `/auth/forgot-password` | non | — | JSON : `{email}` | Web, Flutter | DÉFECTUEUX (reset immédiat sans confirmation) |
| POST | `/auth/change-password` | oui | tous | form : `ancien_mot_de_passe, nouveau_mot_de_passe` | Web ✓ / Flutter ✗ (JSON) | PARTIEL |

### Utilisateurs — `routers/users.py`

| Méthode | Endpoint | Auth | Rôle | Données | Interface | État |
|---|---|---|---|---|---|---|
| GET | `/users/me` | oui | tous | — | Web | DÉFECTUEUX (renvoie `hashed_password`, vérifié) |
| GET | `/users/favoris` | oui | tous | — (renvoie des lignes `Favori`, pas des résidences) | aucune (clients appellent `/favoris`) | inutilisé |
| POST | `/users/favoris/{residence_id}` | oui | tous | — (pas de contrôle d'existence) | aucune | inutilisé |
| DELETE | `/users/favoris/{residence_id}` | oui | tous | — | aucune | inutilisé |

### Résidences — `routers/residences.py`

| Méthode | Endpoint | Auth | Rôle | Données | Interface | État |
|---|---|---|---|---|---|---|
| GET | `/residences/` | non | — | query : `ville, type_logement, disponible, prix_min, prix_max, lat, lng, rayon_km (ignoré), search, limit≤500, offset` | Web, Flutter | PARTIEL |
| GET | `/residences/{id}` | non | — | query : `lat, lng` | Web, Flutter | FONCTIONNEL (API) |
| POST | `/residences/` | oui | tous (usager promu propriétaire) | multipart : `titre, adresse, latitude, longitude, type_logement, prix_par_nuit, photo_facade` + optionnels | Web ✓ / Flutter ✗ | DÉFECTUEUX sur base Alembic (500) |
| PUT | `/residences/{id}` | oui | propriétaire / admin | form : `titre, description, prix_par_nuit, disponible, equipements` | aucune | PARTIEL |
| DELETE | `/residences/{id}` | oui | propriétaire / admin | — | aucune | DÉFECTUEUX (suppression physique) |
| GET | `/residences/{id}/dates-reservees` | non | — | — → `[{debut, fin}]` | Web ✓ / Flutter ✗ | PARTIEL |
| POST | `/residences/{id}/photos` | oui | propriétaire / admin | multipart : `photo` | aucune | inutilisé |
| DELETE | `/residences/{id}/photos` | oui | propriétaire / admin | query : `photo_url` | aucune | inutilisé |
| PUT | `/residences/{id}/equipements` | oui | propriétaire / admin | form : `equipements` (JSON) | aucune | inutilisé |

### Réservations et avis — `routers/reservations.py`

| Méthode | Endpoint | Auth | Rôle | Données | Interface | État |
|---|---|---|---|---|---|---|
| POST | `/reservations/` | oui | tous | JSON : `residence_id, date_debut, date_fin, nb_personnes=1, message?` | Web, Flutter | PARTIEL (500 sur base Alembic) |
| GET | `/reservations/mes-reservations` | oui | tous | — | Web, Flutter | FONCTIONNEL (API) |
| GET | `/reservations/mes-demandes` | oui | propriétaire | — | aucune | doublon de `/proprietaire` |
| GET | `/reservations/proprietaire` | oui | propriétaire | — (ajoute `residence_titre, usager_nom, nb_nuits`) | Web, Flutter | FONCTIONNEL |
| PUT | `/reservations/{id}/statut` | oui | propriétaire / admin | query : `statut ∈ {confirmee, annulee, refusee, terminee}` | Web, Flutter | PARTIEL (aucune règle de transition) |
| POST | `/reservations/{id}/avis` | oui | locataire | query : `note, commentaire` | aucune | doublon (avis v1) |
| GET | `/reservations/residences/{id}/avis` | non | — | — | aucune (clients appellent `/residences/{id}/avis`) | DÉFECTUEUX (500) |
| POST | `/reservations/residences/{id}/avis` | oui | tous | JSON : `note, texte, sous_notes` | aucune | DÉFECTUEUX (illimité, sans séjour) |

### Paiements — `routers/paiements.py`

| Méthode | Endpoint | Auth | Rôle | Données | Interface | État |
|---|---|---|---|---|---|---|
| POST | `/paiements/initier` | oui | locataire de la réservation | JSON : `reservation_id, operateur, numero_telephone` | Web, Flutter (incomplet) | DÉFECTUEUX (500 `NameError`) |
| POST | `/paiements/verifier/{id}` | oui | payeur | — | `frontend/paiement.html` (orphelin) | DÉFECTUEUX (même `NameError` à la confirmation ; « confirmé » forcé en dev) |
| POST | `/paiements/webhook/orange` | **non** | — | JSON libre : `order_id/txnid, status` | Orange | DÉFECTUEUX (non authentifié) |
| POST | `/paiements/webhook/mtn` | **non** | — | JSON libre : `referenceId/externalId, status` | MTN | DÉFECTUEUX (non authentifié) |
| POST | `/paiements/webhook/wave` | **non** | — | JSON libre : `client_reference, payment_status` | Wave | DÉFECTUEUX (non authentifié) |
| GET | `/paiements/mes-paiements` | oui | tous | — | aucune | PARTIEL |
| POST | `/paiements/rembourser/{id}` | oui | admin | — | aucune | PARTIEL (pas d'appel opérateur) |

URL référencées par `mobile_money.py` mais **non déclarées** : `/paiements/callback/orange`, `/paiements/annule`, `/paiements/success`, `/paiements/error` (redirections opérateurs → 404).

### Messagerie — `routers/messages.py`

| Méthode | Endpoint | Auth | Rôle | Données | Interface | État |
|---|---|---|---|---|---|---|
| WS | `/messages/ws/{user_id}?token=` | jeton en query | l'utilisateur lui-même | JSON : `type ∈ {message, typing, read, ping}` | Web ✓ / Flutter ✗ (id de conversation) | À TESTER derrière nginx |
| GET | `/messages/conversations` | oui | tous | — | Web, Flutter (champs mal lus) | FONCTIONNEL (API) |
| GET | `/messages/conversations/{id}/messages` | oui | participant | query : `limit, before_id` | Web, Flutter | FONCTIONNEL |
| POST | `/messages/conversations` | oui | tous | query : `other_user_id, residence_id?` | Web | PARTIEL (500 si destinataire inconnu) |
| GET | `/messages/online-users` | oui | tous | — | aucune | FONCTIONNEL (fuite de présence) |

### Notifications — `routers/notifications.py`

| Méthode | Endpoint | Auth | Rôle | Données | Interface | État |
|---|---|---|---|---|---|---|
| POST | `/notifications/token` | oui | tous | JSON : `fcm_token, platform?` | Web ✓ / Flutter ✗ (`token`) | PARTIEL |
| DELETE | `/notifications/token` | oui | tous | — | aucune | FONCTIONNEL |
| POST | `/notifications/test` | oui | tous | JSON : `type_notif, donnees` | aucune | À TESTER |
| POST | `/notifications/broadcast` | oui | admin | JSON : `type_notif, donnees` | aucune | À TESTER (500 jetons max, silencieux) |

### Hors préfixe

| Méthode | Chemin | Auth | État |
|---|---|---|---|
| GET | `/` , `/health` | non | FONCTIONNEL |
| GET | `/uploads/**` | **non** | public, y compris `uploads/documents` |
| GET | `/docs`, `/openapi.json` | non | exposés en production (vérifié en local) |

## 2. Appels des clients sans route correspondante (404 / 405 / 422)

| Appel client | Fichier (ligne) | Problème | Correction proposée |
|---|---|---|---|
| `GET/POST/DELETE /api/favoris[/{id}]` | `index.html` 5180, 5190 ; `api_service.dart` 233, 240 | route réelle `/api/users/favoris…` ; GET renvoie des `Favori`, Flutter attend des résidences | Aligner les clients sur `/users/favoris` ; GET renvoie les résidences favorites |
| `GET/POST /api/residences/{id}/avis` | `index.html` 5679, 5874 ; `api_service.dart` 218 | route réelle `/api/reservations/residences/{id}/avis` (et GET en 500) | Déplacer les avis sous `/residences/{id}/avis` (garder l'ancienne route en alias), corriger la relation `Avis.user` |
| `POST /api/users/demande-proprietaire` | `index.html` 6399 ; `api_service.dart` 187 | absent | Créer le endpoint + modèle de demande (validation admin) |
| `GET /api/paiements/{id}/statut` | `index.html` 8122 ; `api_service.dart` 309 | absent (réel : `POST /paiements/verifier/{id}`) | Ajouter `GET /paiements/{id}` (lecture seule, sans interroger l'opérateur à chaque appel) |
| `POST /api/paiements/initier` sans `operateur` / `numero_telephone` | `api_service.dart` 297 | 422 | Écran Flutter de choix d'opérateur |
| Lecture de `data.id` après `initier` | `index.html` 8086 | l'API renvoie `paiement_id` → le suivi ne démarre jamais | Schéma de réponse unique |
| `POST /api/auth/change-password` en JSON | `api_service.dart` 175 | l'API attend un formulaire → 422 | Accepter JSON (schéma Pydantic) et formulaire pendant la transition |
| `POST /api/notifications/token` avec `{token}` | `api_service.dart` 367 | champ attendu `fcm_token` → 422 | Corriger Flutter (et accepter l'alias côté API) |
| `POST /api/residences/` avec `titre, type, prix, adresse` + fichiers `photos` | `proprietaire_screens.dart` 103 ; `api_service.dart` 199 | champs `type_logement, prix_par_nuit, latitude, longitude, photo_facade` requis → 422 | Corriger le formulaire Flutter (géocodage de l'adresse) |
| `WS /api/messages/ws/{conversationId}` | `chat_screen.dart` 41 | doit être l'id utilisateur → refus 4001 ; messages envoyés sans `type` | Corriger Flutter ; à terme, déduire l'utilisateur du jeton |

## 3. Écarts de champs (réponse API ↔ modèle client)

| Objet | Champ API | Lu par Flutter | Lu par le web |
|---|---|---|---|
| Résidence | `type_logement` | `type` ✗ | ✓ |
| Résidence | `prix_par_nuit` | `prix` / `price` ✗ (→ 0) | ✓ |
| Résidence | `photo_facade_url`, `photos_supplementaires` | `photos` ✗ (→ aucune photo) | ✓ |
| Résidence | `note_moyenne` | `note` ✗ | ✓ |
| Réservation | `prix_total` | `montant` ✗ (→ 0) | ✓ |
| Réservation | `residence_titre` (seulement sur `/proprietaire`) | `residence_titre` (vide sur `/mes-reservations`) | partiel |
| Dates réservées | `[{debut, fin}]` | `List<DateTime>` ✗ (exception) | ✓ |
| Conversation | `other_user{prenom, nom…}`, `derniere_activite` | `autre_utilisateur`, `dernier_message_date` ✗ | ✓ |
| Message | `sender_id`, `created_at` | `expediteur_id` ✗ | ✓ |
| Avis (v2) | `texte`, `auteur`, `date` (format « 07 December 2026 ») | `commentaire` ✗ | ✓ |
| Paiement (initier) | `paiement_id` | — | `id` ✗ |

**Cause commune** : absence de schémas de réponse partagés. Remède : `response_model` Pydantic sur chaque endpoint, contrat OpenAPI publié, modèles Dart et types TypeScript générés (ou au minimum testés) à partir de ce contrat.

## 4. Endpoints déclarés mais inutilisés

`GET /users/favoris` (appelé sous un autre chemin), `PUT /residences/{id}`, `DELETE /residences/{id}`, `POST|DELETE /residences/{id}/photos`, `PUT /residences/{id}/equipements`, `GET /reservations/mes-demandes`, `POST /reservations/{id}/avis`, `GET /paiements/mes-paiements`, `POST /paiements/rembourser/{id}`, `GET /messages/online-users`, `DELETE /notifications/token`, `POST /notifications/test`, `POST /notifications/broadcast`.

Ils ne sont pas à supprimer : la plupart correspondent à des écrans manquants (édition d'annonce, historique de paiements, administration).
