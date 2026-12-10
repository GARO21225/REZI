# REZI — Cartographie fonctionnelle

> État au 07/12/2026, `main` @ `c8bdb9c`. Statuts : **FONCTIONNEL** (cohérent et vérifié), **PARTIEL**, **DÉFECTUEUX**, **ABSENT**, **À TESTER** (impossible de conclure sans exécution sur l'environnement réel).
> « Vérifié » = testé en exécutant le backend sur PostgreSQL 16 (base jetable). « Web » = `index.html`, « Flutter » = `flutter_app/`.
> ⚠️ Sur une base construite par les migrations Alembic (cas probable de la production), les fonctions marquées † sont en 500 à cause de la dérive de schéma (voir l'audit § 3.2).

## 1. Comptes et authentification

| Fonctionnalité | Backend | Endpoint(s) | Modèle | Interfaces | État |
|---|---|---|---|---|---|
| Inscription avec OTP email | `routers/auth.py` l.86-140, `services/email_service.py` | `POST /api/auth/register/request-otp`, `/register/verify-otp` | `User` + `OTP_STORE` (mémoire) | Web, Flutter | **PARTIEL** — marche sur un seul processus ; OTP perdu au redémarrage, pas de limite d'essais, mot de passe gardé en clair en mémoire |
| Inscription directe sans OTP | `auth.py` l.143-162 | `POST /api/auth/register` | `User` | Web, Flutter (repli automatique) | **DÉFECTUEUX** (contourne l'OTP — vérifié) |
| Connexion email / mot de passe | `auth.py` l.164-171 | `POST /api/auth/login` | `User` | Web, Flutter | **FONCTIONNEL** (vérifié) — sans limitation de tentatives |
| Connexion Google / Apple | `auth.py` l.179-212, `services/social_auth_service.dart` | `POST /api/auth/social-login` | `User` | Flutter | **DÉFECTUEUX** — Firebase non configuré (client : valeurs fictives ; serveur : pas de compte de service) ; `email_verified` non contrôlé |
| Profil (lecture / mise à jour) | `auth.py` l.214-228 | `GET/PUT /api/auth/me` | `User` | Web | **FONCTIONNEL** |
| Profil (2ᵉ route) | `routers/users.py` l.9 | `GET /api/users/me` | `User` | Web | **DÉFECTUEUX** — expose `hashed_password` (vérifié) |
| Mot de passe oublié | `auth.py` l.235-245 | `POST /api/auth/forgot-password` | `User` | Web, Flutter | **DÉFECTUEUX** — réinitialise sans confirmation (vérifié), lien email cassé (`{email_encoded}` littéral) |
| Changement de mot de passe | `auth.py` l.247-257 | `POST /api/auth/change-password` | `User` | Web (OK), Flutter (JSON → 422) | **PARTIEL** |
| Rôles usager / propriétaire / admin | `User.role`, `get_admin_user` | — | `User` | — | **PARTIEL** — `get_admin_user` jamais utilisé ; un usager devient propriétaire automatiquement en publiant |
| Demande « devenir propriétaire » | — | `POST /api/users/demande-proprietaire` (appelé, inexistant) | — | Web, Flutter | **ABSENT** |
| Vérification des pièces d'identité | Champs `carte_identite_url`, `justificatif_domicile_url`, `documents_verified` | aucun | `User` | — | **ABSENT** (le README l'annonce comme fait) |

## 2. Résidences (annonces)

| Fonctionnalité | Backend | Endpoint(s) | Interfaces | État |
|---|---|---|---|---|
| Liste + filtres (ville, type, prix, texte, dispo) | `routers/residences.py` l.40-70 | `GET /api/residences/` | Web (OK), Flutter (paramètre `type` ignoré, champs mal lus) | **PARTIEL** |
| Recherche par rayon | idem | `rayon_km` | Web, Flutter | **DÉFECTUEUX** — paramètre accepté mais ignoré (vérifié) ; pas de PostGIS |
| Distance à l'utilisateur | `res_to_dict` (haversine Python) | `lat`, `lng` | Web | **FONCTIONNEL** (si `lat`/`lng` non nuls ; `lat=0` désactive le calcul) |
| Détail | l.72-76 | `GET /api/residences/{id}` | Web, Flutter | **PARTIEL** (Flutter : prix 0, pas de photos) |
| Publication avec photo de façade | l.78-134 | `POST /api/residences/` | Web (OK), Flutter (envoie `titre/type/prix` + fichiers `photos` → 422) | **DÉFECTUEUX** † — 500 sur base Alembic (vérifié) |
| Modification | l.136-159 | `PUT /api/residences/{id}` | — (aucune interface) | **PARTIEL** — seuls 5 champs modifiables |
| Suppression | l.161-168 | `DELETE /api/residences/{id}` | Admin web (factice, local) | **DÉFECTUEUX** — suppression physique, 500 si réservations liées |
| Photos (ajout / retrait) | l.183-215 | `POST/DELETE /api/residences/{id}/photos` | — | **PARTIEL** (non utilisé, fichiers jamais effacés) |
| Équipements | l.217-232 | `PUT /api/residences/{id}/equipements` | — | **PARTIEL** (non utilisé) |
| Calendrier des dates prises | l.170-180 | `GET /api/residences/{id}/dates-reservees` | Web (OK), Flutter (format mal lu → exception) | **PARTIEL** |
| Favoris | `routers/users.py` | `GET/POST/DELETE /api/users/favoris[/{id}]` | Web et Flutter appellent `/api/favoris…` (404) | **DÉFECTUEUX** côté clients ; le web garde les favoris en local seulement |
| Carte interactive, clusters, itinéraire OSRM, recherche d'adresse | `index.html` (Leaflet, OSRM, Photon, Nominatim) ; Flutter (`flutter_map`, Photon) | services tiers | Web, Flutter | **PARTIEL** — fonctionne avec données démo ; dépend de serveurs tiers publics (OSRM démo, Photon, Nominatim) aux quotas limités |

## 3. Réservations et avis

| Fonctionnalité | Backend | Endpoint(s) | Interfaces | État |
|---|---|---|---|---|
| Réserver avec détection de conflit | `routers/reservations.py` l.33-71 | `POST /api/reservations/` | Web, Flutter | **PARTIEL** † — OK sur base « modèles » (vérifié) ; 500 sur base Alembic (colonne `message`) ; dates passées et `nb_personnes` négatif acceptés ; double réservation possible en concurrence |
| Mes réservations | l.73-77 | `GET /api/reservations/mes-reservations` | Web, Flutter (montant lu à 0) | **PARTIEL** |
| Demandes reçues (propriétaire) | l.79-86 et l.174-199 (doublon) | `GET /mes-demandes`, `GET /proprietaire` | Web, Flutter | **FONCTIONNEL** (deux routes pour la même chose) |
| Confirmer / refuser / terminer | l.88-103 | `PUT /api/reservations/{id}/statut?statut=` | Web, Flutter | **PARTIEL** — aucune règle de transition (un propriétaire peut passer « terminée » avant le séjour, vérifié) ; le locataire ne peut pas annuler sa propre réservation |
| Avis v1 (sur la réservation) | l.105-130 | `POST /api/reservations/{id}/avis` | — | **PARTIEL** (doublon de v2) |
| Avis v2 (table `avis`) | l.142-173 | `GET/POST /api/reservations/residences/{id}/avis` | Web et Flutter appellent `/api/residences/{id}/avis` (404) | **DÉFECTUEUX** — GET en 500 dès qu'un avis existe (vérifié) ; POST illimité sans séjour |
| Facture / partage WhatsApp | `index.html` | — | Web | **PARTIEL** (générée côté client, y compris après une « confirmation simulée ») |

## 4. Paiements Mobile Money

| Fonctionnalité | Backend | Endpoint(s) | Interfaces | État |
|---|---|---|---|---|
| Initier (Orange, MTN, Wave, Moov) | `routers/paiements.py` l.34-117, `services/mobile_money.py` | `POST /api/paiements/initier` | Web, Flutter (champs manquants) | **DÉFECTUEUX** — 500 systématique (vérifié) |
| Vérifier le statut | l.129-171 | `POST /api/paiements/verifier/{id}` | Web/Flutter appellent `GET /paiements/{id}/statut` (404) ; `frontend/paiement.html` (orphelin) appelle la bonne route | **DÉFECTUEUX** ; en dev : toujours « confirmé » |
| Webhooks opérateurs | l.173-228 | `POST /api/paiements/webhook/{orange,mtn,wave}` | Opérateurs | **DÉFECTUEUX** — non authentifiés, confirment n'importe quel paiement (vérifié) |
| Historique | l.230-245 | `GET /api/paiements/mes-paiements` | — | **PARTIEL** † (colonnes absentes sur base Alembic) |
| Remboursement | l.247-266 | `POST /api/paiements/rembourser/{id}` | — | **PARTIEL** — changement de statut seulement, aucun appel opérateur |
| Intégration réelle Orange / MTN / Wave / Moov | `mobile_money.py` | — | — | **ABSENT** (Orange : devise de test, pas d'OAuth ; MTN : authentification incorrecte ; Wave : plausible mais non vérifiée ; Moov : rien). Aucune preuve de compte marchand. |

## 5. Messagerie

| Fonctionnalité | Backend | Endpoint(s) | Interfaces | État |
|---|---|---|---|---|
| Conversations 1-à-1 (liste, création) | `routers/messages.py` l.191-295 | `GET/POST /api/messages/conversations` | Web, Flutter (champs mal lus) | **PARTIEL** — destinataire inexistant → 500, conversation avec soi-même acceptée (vérifié) |
| Historique paginé + lu | l.225-259 | `GET /api/messages/conversations/{id}/messages` | Web, Flutter | **FONCTIONNEL** (accès vérifié) |
| Temps réel (message, saisie, lu, présence) | l.55-186 | `WS /api/messages/ws/{user_id}?token=` | Web (OK en direct), Flutter (mauvais identifiant → refus) | **À TESTER** derrière nginx (pas d'en-têtes `Upgrade`) ; `typing`/`read` sans contrôle d'appartenance |
| Utilisateurs en ligne | l.298-300 | `GET /api/messages/online-users` | — | **FONCTIONNEL** (expose les identifiants de tous les connectés) |
| Groupes, pièces jointes, recherche, messages système | — | — | — | **ABSENT** |

## 6. Notifications

| Fonctionnalité | Backend | Endpoint(s) | Interfaces | État |
|---|---|---|---|---|
| Enregistrer / retirer le jeton FCM | `routers/notifications.py` | `POST/DELETE /api/notifications/token` | Web (OK), Flutter (champ `token` → 422) | **PARTIEL** |
| Envoi push FCM | `services/firebase_notifications.py` | `POST /test`, `POST /broadcast` (admin) | — | **À TESTER** (pas de compte de service) — **jamais déclenché par un événement métier** |
| Centre de notifications | `index.html` (`NOTIFS_DEMO`) | — | Web | **DÉFECTUEUX** — notifications inventées |
| Emails transactionnels (OTP, bienvenue, mot de passe) | `email_service.py` (Resend) | — | — | **PARTIEL** — fonctionne si la clé est valide ; clé exposée (à révoquer) |
| SMS | annoncé dans l'UI (« Un SMS de confirmation vous a été envoyé ») | — | — | **ABSENT** (texte trompeur) |

## 7. Administration

| Fonctionnalité | Où | État |
|---|---|---|
| Panneau admin (utilisateurs, résidences, stats) | `index.html` `renderAdmin()` | **DÉFECTUEUX** — 100 % factice (`USERS_DEMO`, suppression locale) |
| API d'administration (liste utilisateurs, modération, validation de documents) | — | **ABSENT** |
| Diffusion de notification | `POST /api/notifications/broadcast` | **À TESTER** |

## 8. Plateforme

| Fonctionnalité | État |
|---|---|
| PWA (manifest + service worker) | **PARTIEL** — deux manifestes et deux `sw.js` |
| App mobile Flutter (Android/iOS) | **À TESTER** (non compilée pendant l'audit ; docs de build présentes) |
| App Capacitor | **DÉFECTUEUX** (`webDir` sans `index.html`) |
| Multilingue | **PARTIEL** (web uniquement) |
| HTTPS | **ABSENT** dans la configuration du dépôt |
| Sauvegarde / restauration | **DÉFECTUEUX** (voir audit § 5) — à vérifier sur le serveur |
| Tests automatisés / CI | **ABSENT** |

## 9. Vision cible — couverture actuelle

| Module de la vision | État |
|---|---|
| Commercialisation (vente) | **ABSENT** (location courte durée uniquement, prix « par nuit ») |
| Location / gestion locative (baux, loyers, quittances) | **ABSENT** |
| Propriétaires / clients / agences / agents | **ABSENT** (rôle texte sur `User`) |
| CRM (prospects, pipeline, relances) | **ABSENT** |
| Transactions collaboratives (notaire, géomètre, banque) | **ABSENT** |
| Cartographie PostGIS (parcelles, zones, GeoJSON/KML) | **ABSENT** (points lat/lng uniquement) |
| 3D / visites 360° / Digital Twin | **ABSENT** |
| Bâtiments / niveaux / unités / équipements / maintenance | **ABSENT** (`equipements` = liste de libellés) |
| Tableaux de bord décisionnels | **ABSENT** (KPI web calculés sur données démo) |
| Automatisation des processus | **ABSENT** |
| Multi-devises | **ABSENT** (XOF implicite) |
| Journal d'audit | **ABSENT** |
