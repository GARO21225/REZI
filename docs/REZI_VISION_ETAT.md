# REZI — Cahier des charges → application réelle (état au 10/12/2026)

Une seule application : **le site d'origine** (carte, séjours, Yango, itinéraires) à la racine. Le compte de
chaque utilisateur contient ses séjours, achats/ventes, locations et, pour les professionnels, l'**Espace agence**.
L'application mobile Flutter est servie sous `/app/` (et compilable pour Android / iOS). La vitrine
**Luxury 360** (`/pro/luxe/<id>`) est volontairement une expérience distincte.

Statuts : **FONCTIONNEL** (vérifié par tests automatiques et/ou navigateur), **PARTIEL**, **ABSENT**,
**À ACTIVER** (prêt dans le code, demande une action sur le serveur ou un compte externe).

## Les 14 points de la vision

| # | Point du cahier des charges | Où dans l'application | Statut | Reste à faire |
|---|---|---|---|---|
| 1 | Commercialisation | Site : Séjourner / Louer / Acheter sur la carte, fiche du bien, demande de visite ; Agence → Biens (statut, médias, vitrine Luxury) | FONCTIONNEL | **Faire une offre depuis la fiche** : l'API existe, le bouton manque côté acheteur |
| 2 | Location et gestion locative | Agence → Loyers (baux, paiements, quittances, impayés) ; Compte → Mes locations (locataire) ; rappels automatiques (Celery) | FONCTIONNEL | — |
| 3 | Propriétaires, clients, agences | Agence → Clients, Membres ; création d'agence ; demande « devenir propriétaire » | FONCTIONNEL | — |
| 4 | CRM | Agence → Demandes (du site), Clients (fiche + historique), Affaires, Agenda (comptes rendus), Tableau de bord | FONCTIONNEL | Relances : créées par les tâches automatiques, pas encore d'écran de saisie |
| 5 | Transactions | Agence → Ventes (offres, dossier) ; Compte → Mes achats & ventes | FONCTIONNEL | Modèles de déroulé personnalisés : API seulement |
| 6 | Collaboration entre intervenants | Dossier : notaire, géomètre, expert, banque invités ; documents par rôle ; validation des étapes par le bon rôle ; discussion ; tâches | FONCTIONNEL | — |
| 7 | Cartographie / SIG | Carte du site (fond auto-hébergé prêt), carte de l'agence, PostGIS, export GeoJSON/KML | PARTIEL | **Analyse de l'environnement d'un bien** (API prête, non affichée) ; import GeoJSON/KML (API seulement) ; fond de carte : `scripts/fond-de-carte.sh` à lancer sur le serveur |
| 8 | Visualisation 3D | Maquette GLB du bien (vitrine Luxury) et du bâtiment (Agence → Patrimoine) | FONCTIONNEL | Maquettes à fournir (relevé, architecte) : aucune générée artificiellement |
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
| Tablette | **ABSENT** : pas d'organisation en panneaux spécifique (le site s'affiche, mais sans disposition pensée pour la tablette) |
| Luxury 360 | `/pro/luxe/<id>` : vitrine premium, 360°, 3D, quartier, demande de visite privée |

## Infrastructure

| Élément | Statut |
|---|---|
| HTTPS (port 8443, Let's Encrypt d'adresse IP) | À ACTIVER : `bash scripts/activer-https.sh` |
| Fond de carte auto-hébergé | À ACTIVER : `bash scripts/fond-de-carte.sh` |
| Sauvegardes, supervision (Uptime Kuma) | FONCTIONNEL (supervision : moniteurs à créer, voir la doc) |
| Paiements Mobile Money | Désactivés tant qu'aucun compte marchand n'est configuré (aucune simulation en production) |
| E-mails | Clé Resend à révoquer et remplacer (signalée lors de l'audit) ; domaine nécessaire pour l'expéditeur |

## Prochaines étapes, dans l'ordre

1. Bouton **« Faire une offre »** sur la fiche d'un bien à vendre (acheteur) + suivi de ses offres dans « Mes achats & ventes ».
2. **Environnement du bien** sur la fiche (écoles, santé, commerces, transports à proximité — données importées, avec leur source).
3. **Expérience tablette** : panneaux carte + fiche côte à côte, mode présentation client, inspections.
4. Application mobile : 360° et offres.
5. Messagerie : conversations de groupe et recherche dans le site.
