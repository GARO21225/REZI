# REZI — Cahier des charges → application réelle (état au 11/12/2026)

Une seule application : **le site d'origine** (carte, séjours, Yango, itinéraires) à la racine. Le compte de
chaque utilisateur contient ses séjours, achats/ventes, locations et, pour les professionnels, l'**Espace agence**.
L'application mobile Flutter est servie sous `/app/` (et compilable pour Android / iOS). La vitrine
**Luxury 360** (`/pro/luxe/<id>`) est volontairement une expérience distincte.

Statuts : **FONCTIONNEL** (vérifié par tests automatiques et/ou navigateur), **PARTIEL**, **ABSENT**,
**À ACTIVER** (prêt dans le code, demande une action sur le serveur ou un compte externe).

## Les 14 points de la vision

| # | Point du cahier des charges | Où dans l'application | Statut | Reste à faire |
|---|---|---|---|---|
| 1 | Commercialisation | Site : Séjourner / Louer / Acheter sur la carte, fiche du bien, demande de visite, **offre d'achat** ; Agence → Biens (statut, médias, vitrine Luxury) | FONCTIONNEL | — |
| 2 | Location et gestion locative | Agence → Loyers (baux, paiements, quittances, impayés) ; Compte → Mes locations (locataire) ; rappels automatiques (Celery) | FONCTIONNEL | — |
| 3 | Propriétaires, clients, agences | Agence → Clients, Membres ; création d'agence ; demande « devenir propriétaire » | FONCTIONNEL | — |
| 4 | CRM | Agence → Demandes (du site), Clients (fiche + historique), Affaires, Agenda (comptes rendus), Tableau de bord | FONCTIONNEL | Relances : créées par les tâches automatiques, pas encore d'écran de saisie |
| 5 | Transactions | Agence → Ventes (offres, dossier) ; Compte → Mes achats & ventes | FONCTIONNEL | Modèles de déroulé personnalisés : API seulement |
| 6 | Collaboration entre intervenants | Dossier : notaire, géomètre, expert, banque invités ; documents par rôle ; validation des étapes par le bon rôle ; discussion ; tâches | FONCTIONNEL | — |
| 7 | Cartographie / SIG | Carte du site : **couche Infrastructures** (écoles, santé, marchés, transports… filtrables) ; fiches bien et résidence : **mini-carte « À proximité »** avec distances et zones à risque ; carte de l'agence ; import GeoJSON / KML ; PostGIS | FONCTIONNEL | Charger les données OpenStreetMap sur le serveur : `docker compose exec backend python importer_infrastructures.py` ; fond de carte : `scripts/fond-de-carte.sh` |
| 8 | Visualisation 3D | **Visite 3D à pied** dans la maquette GLB (première personne, collisions, marches, mini-plan, pièces ; clavier / souris ou joystick tactile) : fiche, présentation, patrimoine, Luxury 360 | FONCTIONNEL | Maquettes réelles à fournir (Polycam LiDAR, Matterport, architecte) : `docs/VISITE_3D_ET_INFRASTRUCTURES.md` |
| 9 | Visites 360° | Fiche du bien / de la résidence : plusieurs pièces, passages ; ajout par le propriétaire ou l'agence | FONCTIONNEL (web) | Application mobile Flutter : pas encore de 360° |
| 10 | Digital Twin | Agence → Patrimoine : bâtiment, niveaux, lots, équipements, interventions, coûts, maquette 3D | FONCTIONNEL | Plans par niveau : API seulement |
| 11 | Résidences, bâtiments, appartements, équipements | Résidences (site) + Patrimoine (agence) | FONCTIONNEL | — |
| 12 | Communication temps réel | Messagerie du site (WebSocket), discussion des dossiers, lien visio Jitsi, notifications | PARTIEL | Conversations de groupe et recherche : API seulement ; Jitsi auto-hébergé non installé (serveur public par défaut) |
| 13 | Tableaux de bord | Compte → Vue d'ensemble ; Agence → Tableau de bord, Loyers ; Administration | FONCTIONNEL | Graphiques d'évolution (tendances mensuelles) absents |
| 14 | Automatisation | Celery + Valkey : rappels de loyers, relances CRM ; Activepieces prêt | À ACTIVER | Activepieces : `docs/SUPERVISION_AUTOMATISATION.md` (espace disque) |

## Les expériences

| Expérience | État |
|---|---|
| Web (site) | Une seule application ; espace client et espace agence dans le compte ; adaptée au téléphone (vérifié 390 px) |
| Mobile (Flutter) | Recherche, fiches, favoris, réservations, messagerie, dossiers, locations, prospects / agenda / photos pour les agents. **Manque** : 360°, offres |
| Tablette | PARTIEL : sur écran tactile de 769 à 1366 px, espace de travail plein écran (cibles tactiles 44 px, onglets visibles) ; **présentation au client** plein écran (fiche, photos, 360°, plans, 3D, glisser / flèches). Reste : mode inspection / relevés terrain hors ligne |
| Luxury 360 | `/pro/luxe/<id>` : vitrine premium, 360°, 3D, quartier, demande de visite privée |

## Infrastructure

| Élément | Statut |
|---|---|
| HTTPS sur le port 8081 (Let's Encrypt d'adresse IP) | À ACTIVER : `bash scripts/activer-https.sh` |
| Fond de carte auto-hébergé | À ACTIVER : `bash scripts/fond-de-carte.sh` |
| Sauvegardes, supervision (Uptime Kuma) | FONCTIONNEL (supervision : moniteurs à créer, voir la doc) |
| Paiements Mobile Money | Désactivés tant qu'aucun compte marchand n'est configuré (aucune simulation en production) |
| E-mails | Clé Resend à révoquer et remplacer (signalée lors de l'audit) ; domaine nécessaire pour l'expéditeur |

## Gérer et supprimer soi-même (comme les plateformes de réservation) — 11/12/2026

| Quoi | Où | Règle |
|---|---|---|
| Modifier son annonce (titre, description, adresse, type, prix, capacité, pièces, m²) | Mon compte → Mes résidences → ✏️ Modifier | La fiche « bien » liée suit |
| Ajouter / retirer des photos | Fenêtre « Modifier » | La photo de façade reste obligatoire |
| Supprimer son annonce | Mes résidences → 🗑️ Supprimer | Avec réservations ou avis : retirée du site, historique conservé |
| Supprimer un message envoyé | Messagerie → 🗑️ sous son message | Pour tout le monde ; pièce jointe effacée du serveur |
| Supprimer une conversation | Messagerie → 🗑️ en haut | Pour soi seulement ; réapparaît si un nouveau message arrive |
| Supprimer une notification / toutes | Cloche → 🗑️ / « Tout supprimer » | Mobile : la cloche affiche enfin les vraies notifications |
| Supprimer son avis | Fiche du logement → avis | Note de la résidence recalculée |
| Supprimer son compte | Mon profil → Supprimer mon compte (mot de passe) | Anonymisation ; réservations et paiements gardés sans nom |
| Agence : relances, déroulés de vente, plans par niveau | Espace agence | Voir lot D |

## Prochaines étapes, dans l'ordre

1. ~~Faire une offre~~ et ~~Autour du bien~~ : faits (10/12/2026).
2. **Tablette** : mode inspection / relevé terrain (check-list par pièce, photos, hors ligne).
3. Application mobile : 360° et offres.
4. ~~Messagerie : groupes et recherche~~ : faits (11/12/2026).
