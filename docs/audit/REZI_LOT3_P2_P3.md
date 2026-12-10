# REZI — Lot 3 : exploitation (P2) et nouveaux modules métier (P3)

> Suite des lots [1 (P0)](REZI_LOT1_CORRECTIONS_P0.md) et [2 (P1)](REZI_LOT2_P1.md), même branche, **non déployé**.
> Architecture : [docs/ARCHITECTURE.md](../ARCHITECTURE.md) · Exploitation : [docs/ENVIRONNEMENTS.md](../ENVIRONNEMENTS.md) · Données personnelles : [docs/DONNEES_PERSONNELLES.md](../DONNEES_PERSONNELLES.md)

## Avant de déployer (en plus des lots 1 et 2)

- **Migrations 010 à 019** : toutes additives et rejouables. La 010 active l'extension **PostGIS** (fournie par l'image `postgis/postgis` du projet). La 011 convertit les montants en `NUMERIC` (sans perte). La 013 crée un **bien** pour chaque résidence existante. La 018 reprend les conversations existantes dans la nouvelle table des participants. La 019 crée les tables de la gestion locative.
- **Nouveau service `web`** dans `docker-compose.yml` (application React servie sous `/pro/`). La première construction télécharge les dépendances npm.
- **Tuiles de carte** : par défaut, celles d'OpenStreetMap (usage modéré, attribution affichée). Pour la production, il faut définir `VITE_TUILES_URL` vers un serveur de tuiles auto-hébergé ou un fournisseur.
- **Visioconférence** : `JITSI_URL` vaut par défaut `https://meet.jit.si` (service public). Un serveur Jitsi auto-hébergé est recommandé pour la confidentialité des échanges.
- **Couches SIG** : elles sont vides à l'installation. Aucune donnée n'est inventée : on importe des fichiers GeoJSON ou KML de sources réelles (relevés, exports OpenStreetMap, plans d'urbanisme), avec leur source.

## P2 — Exploitation et fondations techniques

| Sujet | Réalisé |
|---|---|
| PostGIS | Position géographique des résidences et des biens (déclencheur depuis latitude/longitude), index spatiaux, recherche `ST_DWithin`, export GeoJSON |
| Montants et devises | `NUMERIC(14,2)`, devises XOF / EUR / USD. Paiement Mobile Money toujours en XOF, au taux saisi par un admin et conservé sur le paiement. Seule la parité fixe officielle EUR/XOF est préremplie |
| Journal d'audit | Actions sensibles tracées (qui, quoi, objet, IP), aucune valeur secrète recopiée ; consultation admin |
| Administration | `/api/admin` : statistiques réelles (paiements simulés exclus), comptes (rôle, activation, pièces ; sessions fermées au changement de droits), réservations, paiements, modération des avis, journal |
| Journaux | JSON, identifiant de requête, aucun paramètre d'URL écrit (le jeton WebSocket ne s'écrit plus nulle part) ; rotation Docker |
| Santé | `/ready` (base joignable et dernière migration appliquée), healthcheck Docker |
| Environnements | `docker-compose.staging.yml` (test sur le même VPS, port 8082, données séparées) ; procédures de mise à jour et de reprise après incident |
| Données personnelles | Export complet du compte ; suppression par anonymisation (historique comptable conservé sans identité) |

## P3 — Modules métier (`backend/modules/`)

| Module | Contenu |
|---|---|
| **organisations** | Agences, promoteurs, syndics, notaires, géomètres, experts, banques ; membres et rôles (responsable, administrateur, agent, lecteur) ; données cloisonnées par organisation |
| **biens** | Biens (référence RZ-AAAA-NNNNNN) en vente, location, saisonnier ou vente et location ; statut commercial et prix exacts ; recherche publique et géographique. Médias : photo, vidéo, plan, visite 360°, modèle 3D. Documents **privés** (titre foncier, ACD…) et mandats. Structure physique : parcelles (GeoJSON, surface calculée), bâtiments, niveaux, lots. **Transition** : chaque résidence a son bien |
| **crm** | Clients multi-profils, prospects, opportunités (pipeline), interactions, rendez-vous et visites avec compte rendu, relances, fiche client avec chronologie. Tableau de bord : prospects, visites, offres, dossiers en cours et finalisés, chiffre d'affaires, conversion, performance des agents. Formulaire public « contacter / visite privée » |
| **transactions** | Offres et contre-offres ; dossier (TX-AAAA-NNNNNN) avec participants (acheteur, vendeur, agence, notaire, géomètre, expert, banque, observateur). Déroulé configurable, par défaut les **13 étapes** du cahier des charges, chaque étape validée **uniquement par le rôle responsable** avec ses documents requis. Documents privés visibles selon le rôle, tâches, discussion, historique. REZI coordonne sans se substituer aux professionnels |
| **patrimoine** (jumeau numérique) | Équipements par bâtiment, niveau ou lot (position dans le modèle 3D fourni), interventions de maintenance et leur suivi, vue « jumeau » avec indicateurs et coûts |
| **sig** | Zones et points d'intérêt importés avec leur source. Import GeoJSON / KML (XML durci contre les fichiers piégés), export GeoJSON / KML. Environnement d'un bien : zones, alertes inondation, points d'intérêt proches. Distances |
| **location** (gestion locative) | Bail établi par le propriétaire du bien ou l'agence sous mandat (un seul bail en cours par bien), locataire rattaché à son compte REZI s'il en a un. Échéance mensuelle loyer + charges, premier et dernier mois **au prorata**, jamais de mois futur. Encaissements **reçus** (espèces, virement, Mobile Money, chèque) imputés du plus ancien au plus récent ; ni trop-perçu ni paiement daté dans le futur ; rien n'est supprimé. **Quittance** numérotée (QT-AAAA-NNNNNN) imprimable, seulement pour une échéance soldée. Résiliation sans effacer les échéances émises. Tableau de bord : attendu, encaissé, impayés, taux de recouvrement |
| **tâches planifiées** (`services/planificateur.py`, `taches.py`) | Conteneur **Celery** relié à **Valkey** toutes les 15 min (pas de crontab ; sans Valkey, l'API les exécute elle-même) : rappel au locataire et alerte au gestionnaire pour chaque échéance en retard, rappel à l'agent pour chaque relance CRM échue — **une seule fois** par élément (daté en base), un seul processus à la fois (verrou PostgreSQL) |
| **messagerie v2** | Groupes, participants et administrateurs, pièces jointes privées, recherche, lecture par participant, messages système, lien de visioconférence Jitsi. Conversations existantes reprises |

## Interfaces

| Expérience | Réalisé |
|---|---|
| **REZI Web Pro** (`web/`, sous `/pro/`) | React 19 + TypeScript + Vite + Tailwind CSS 4 + MapLibre. Connexion, tableau de bord, biens (liste, création avec position GPS du terrain, fiche avec photos prises au téléphone et statut), CRM (pipeline, clients, agenda), transactions (étapes, participants, documents, discussion), carte (biens et zones), patrimoine (indicateurs, modèle 3D, équipements), **gestion locative** (baux, échéancier, encaissements, quittance imprimable). Mise en page **bureau** (barre latérale), **tablette** (icônes, cibles tactiles 44 px, pipeline défilant), **mobile** (barre d'onglets en bas) |
| **REZI Luxury 360** (`/pro/luxe/{id}`) | Vitrine premium distincte (sombre, or, typographie serif), mêmes données et services : présentation des pièces (photos regroupées par pièce), **visite immersive à plusieurs pièces** (Pannellum : une photo 360° ou un panorama de téléphone par pièce, flèches de passage placées d'un clic dans l'éditeur de la fiche du bien, barre des pièces), visite externe en iframe isolée, maquette 3D GLB/glTF (Three.js), quartier (points d'intérêt, alertes, carte), demande de visite privée (→ CRM de l'agence) |
| App Flutter (mobile) | Profil → **Mes locations** (locataire) : reste à payer, échéancier, retards, numéros de quittance. Profil → **Mes dossiers** : avancement étape par étape, validation des étapes qui reviennent à mon rôle, documents visibles, discussion. Profil → **Espace professionnel** (agents) : agenda des 30 prochains jours avec compte rendu de visite (réalisé / absent / annulé, intérêt du client), prospects saisis sur le terrain (fiche client + prospect, consentement), note d'appel / WhatsApp, qualification ou perte avec motif, **photos des biens** prises avec l'appareil photo ou la galerie (compressées avant l'envoi, classées par pièce). Le pipeline complet, les biens et les transactions côté agence restent dans REZI Web Pro |

## Vérifications

| Vérification | Résultat |
|---|---|
| `pytest` sur PostgreSQL 16 + PostGIS | ✅ 105 tests (dont migrations sur 3 états de base et reprises de données, vente complète de l'offre à la clôture, cloisonnement des organisations, documents par rôle, WebSocket de groupe, import KML piégé) |
| `pip-audit` / `npm audit --omit=dev` | ✅ 0 vulnérabilité |
| Web Pro : TypeScript strict, Vitest (4), build de production | ✅ ; écrans lourds (carte, 3D, 360°) chargés à la demande |
| Navigateur (Chromium) sur bureau, iPad Pro 11, Pixel 7 et iPhone SE (320 px), avec données saisies par l'API | ✅ aucune erreur JavaScript ; visite 360° et rendu WebGL 3D affichés ; bail créé depuis l'interface, paiement, quittance ouverte. Corrigé au passage : sur un écran de 320 px, le tableau « Performance des agents » élargissait la page (367 px) et la barre d'onglets du bas sortait de l'écran ; aucun débordement horizontal sur les 9 écrans contrôlés |
| nginx (`nginx -t`) et `docker compose config` | ✅ |
| Flutter : `flutter analyze` (0 erreur), `flutter test` (18 : contrats API ↔ Dart + parcours des écrans pro avec vérification des requêtes envoyées), `flutter build web` | ✅ — a révélé et corrigé : un plantage au rafraîchissement de « Réservations reçues » (`setState` qui renvoyait un `Future`) ; des photos invisibles dans l'app installée (adresses `/uploads/…` relatives, sans serveur pour les résoudre) |

**Non vérifié** : le déploiement sur le VPS, la construction des images Docker (pas de démon Docker dans l'environnement de travail), l'affichage des tuiles OpenStreetMap (réseau de l'environnement de test), les intégrations de paiement réelles.

## Licences des composants ajoutés

GeoAlchemy2 (MIT), defusedxml (PSF), email-validator (Unlicense), Celery et Kombu (BSD-3), client redis-py (MIT), Valkey (BSD-3 — retenu plutôt que Redis, dont le serveur est passé sous licences AGPL / SSPL / RSAL), React et React Router (MIT), Vite (MIT), Tailwind CSS (MIT), MapLibre GL JS (BSD-3), Three.js (MIT), Pannellum (MIT), Vitest et Testing Library (MIT). Tous peuvent être utilisés dans un produit commercial.

## Suite proposée

1. **Déploiement** (avec toi) : domaine, HTTPS, mise à jour du VPS (migrations 006 à 019), première sauvegarde testée.
2. Jetons courts avec renouvellement (touche les trois clients, dont le site historique : à faire une fois le site historique remplacé ou en transition), schémas de réponse sur les routes historiques.
3. Quittance imprimable directement depuis l'app mobile (aujourd'hui : depuis REZI Web Pro).
