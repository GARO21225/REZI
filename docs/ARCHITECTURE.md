# REZI — Architecture

**Monolithe modulaire** : une seule application FastAPI, une seule base PostgreSQL/PostGIS,
des modules indépendants fonctionnellement (pas de microservices).

```
backend/
  main.py            point d'entrée : configuration, middlewares, routeurs
  config.py          configuration (variables d'environnement uniquement)
  journalisation.py  journaux JSON + identifiant de requête
  models/ routers/   socle historique (comptes, résidences, réservations, paiements, messagerie…)
  services/          services transverses : limitation, audit, notifications, devises, stockage…
  modules/           domaines métier (nouveaux) — chacun : models.py, routes.py, services.py
    commun.py          types partagés (Montant)
    organisations/     agences, promoteurs, notaires, banques… ; membres et rôles (responsable,
                       administrateur, agent, lecteur) ; contrôle d'accès `acces.exiger()`
    biens/             biens (Property), médias, documents privés, mandats ;
                       structure physique : parcelles → bâtiments → niveaux → lots
    crm/               clients, prospects (leads), opportunités (pipeline), interactions,
                       rendez-vous et visites (comptes rendus), relances, tableau de bord,
                       formulaire public « contacter / visiter » sur un bien
    transactions/      offres et contre-offres (négociation) ; dossiers de transaction (TX-AAAA-NNNNNN) :
                       participants et rôles (acheteur, vendeur, agence, notaire, géomètre, expert,
                       banque, observateur), déroulé d'étapes configurable (13 étapes par défaut),
                       chaque étape validée par le rôle responsable avec ses documents requis,
                       documents privés visibles par rôle, tâches, fil de discussion, historique
    patrimoine/        jumeau numérique : équipements par bâtiment / niveau / lot (position dans le
                       modèle 3D fourni), demandes d'intervention et leur suivi, vue « jumeau »
                       (structure, équipements, interventions, indicateurs, coûts)
    sig/               couches de zones et de points d'intérêt (données importées avec leur source),
                       import GeoJSON / KML (XML durci), export GeoJSON / KML, environnement d'un
                       bien (zones, alertes inondation, points d'intérêt proches), distances
    location/          gestion locative : baux (BL-AAAA-NNNNNN), échéancier mensuel (prorata du premier
                       et du dernier mois, jamais de mois futur), encaissements reçus imputés du plus
                       ancien au plus récent, quittances numérotées (QT-…) pour les échéances soldées,
                       tableau de bord (attendu, encaissé, impayés, recouvrement)
  services/planificateur.py  tâches périodiques (rappels de loyers en retard, relances CRM échues) :
                       une seule fois par élément, verrou PostgreSQL
  taches.py          Celery (BSD-3) : conteneur « taches » (worker + ordonnanceur) relié à Valkey
                       (BSD-3) ; sans Valkey, l'API exécute elle-même les tâches périodiques
  registre_modeles.py  charge tous les modèles (worker, scripts) 
  alembic/versions/  migrations (seule façon de modifier le schéma ; toutes additives)
  tests/             pytest sur PostgreSQL/PostGIS réel
```

## Interfaces

| Dossier | Public | Technologie |
|---|---|---|
| `web/` (servi sous `/pro/`) | REZI Web Pro (agences, gestionnaires) et REZI Luxury 360 (`/pro/luxe/{id}`) | React + TypeScript + Vite + Tailwind CSS, MapLibre, Three.js, Pannellum |
| `index.html` (racine du site) | **site public REZI** (carte d'abord, à la manière d'Airbnb et de Yango : recherche sur la carte, réservations, itinéraires) — expérience client principale, améliorée sur place | HTML / JavaScript, Leaflet |
| `flutter_app/` (sous `/app/` et applications mobiles) | clients et agents sur téléphone | Flutter |

## Règles

- Un module n'écrit pas dans les tables d'un autre module ; il passe par ses services.
- Toute route d'un nouveau module a des schémas Pydantic d'entrée et de sortie (`response_model`).
- Montants : `NUMERIC` en base, `Decimal` en Python, `modules.commun.Montant` dans l'API (nombre JSON).
- Fichiers : `services/stockage` — photos publiques (`/uploads/photos`) ou fichiers privés
  (`uploads/prive`, servis uniquement par une route qui vérifie les droits).
- Actions sensibles : `services.audit.journaliser()`.
- Notifications : `services.notifications.notifier()`.

## Modèle de données principal

```
User ─┬─ MembreOrganisation ── Organisation
      │
      ├─ Bien (reference RZ-AAAA-NNNNNN, mode vente / location / saisonnier, statut commercial)
      │    ├─ MediaBien (photo, vidéo, plan, visite 360°, modèle 3D)
      │    ├─ DocumentBien (privé : titre foncier, ACD, plans…)
      │    ├─ Mandat (agence, exclusif / simple / gestion)
      │    └─ Parcelle / Batiment / Lot (structure physique, géométries PostGIS)
      │
      └─ Residence (ancien modèle, location courte durée) ── Bien (1 pour 1, transition)
           └─ Reservation ── Paiement, Avis
```

## Transition Résidence → Bien

1. Migration 013 : chaque résidence existante reçoit un bien (`biens.residence_id`), photos copiées.
2. Une résidence publiée par l'ancienne API crée aussitôt son bien ; archivée ou supprimée, son bien suit.
3. Les réservations courte durée restent sur `residence_id` ; les nouvelles fonctions (CRM, transactions)
   utilisent `bien_id`.
