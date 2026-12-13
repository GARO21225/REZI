# REZI — Cahier des charges → application réelle (état au 12/12/2026)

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
| 4 | CRM | Agence → Demandes (du site), Clients (fiche + historique), Affaires, Agenda (comptes rendus), Tableau de bord | FONCTIONNEL | — (relances automatiques + saisie à la main dans Agence → Agenda, vérifié le 13/12/2026) |
| 5 | Transactions | Agence → Ventes (offres, dossier) ; Compte → Mes achats & ventes | FONCTIONNEL | — (déroulés personnalisés : Agence → Ventes → « Créer un déroulé », vérifié le 13/12/2026) |
| 6 | Collaboration entre intervenants | Dossier : notaire, géomètre, expert, banque invités ; documents par rôle ; validation des étapes par le bon rôle ; discussion ; tâches | FONCTIONNEL | — |
| 7 | Cartographie / SIG | Carte du site : **couche Infrastructures** (écoles, santé, marchés, transports… filtrables) ; fiches bien et résidence : **mini-carte « À proximité »** avec distances et zones à risque ; carte de l'agence ; import GeoJSON / KML ; PostGIS | FONCTIONNEL | Charger les données OpenStreetMap sur le serveur : `docker compose exec backend python importer_infrastructures.py` ; fond de carte : `scripts/fond-de-carte.sh` |
| 8 | Visualisation 3D | **Visite 3D à pied** dans la maquette GLB (première personne, collisions, marches, mini-plan, pièces ; clavier / souris ou joystick tactile) : fiche, présentation, patrimoine, Luxury 360 | FONCTIONNEL | Maquettes réelles à fournir (Polycam LiDAR, Matterport, architecte) : `docs/VISITE_3D_ET_INFRASTRUCTURES.md` |
| 9 | Visites 360° | Fiche du bien / de la résidence : plusieurs pièces, passages ; ajout par le propriétaire ou l'agence | FONCTIONNEL | — (l'application Android affiche le site lui-même : mêmes visites 360°) |
| 10 | Digital Twin | Agence → Patrimoine : bâtiment, niveaux, lots, équipements, interventions, coûts, maquette 3D | FONCTIONNEL | — (plans par niveau : Agence → Patrimoine → niveau → « Plan ») |
| 11 | Résidences, bâtiments, appartements, équipements | Résidences (site) + Patrimoine (agence) | FONCTIONNEL | — |
| 12 | Communication temps réel | Messagerie du site (WebSocket), discussion des dossiers, lien visio Jitsi, notifications | FONCTIONNEL | Groupes (« Nouveau groupe ») et recherche dans la messagerie, vérifiés le 13/12/2026 ; Jitsi auto-hébergé non installé (serveur public par défaut) |
| 13 | Tableaux de bord | Compte → Vue d'ensemble ; Agence → Tableau de bord, Loyers ; Administration | FONCTIONNEL | — (Agence → Tableau de bord : 6 graphiques sur 12 mois, données réelles, `/api/crm/{org}/evolution`) |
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

## Séjours : comparaison avec Airbnb / Booking (11/12/2026)

| Fonction des plateformes | Avant | Maintenant |
|---|---|---|
| Recherche par dates | Champs présents mais **sans effet** | Seuls les logements libres sur toute la période (réservations, dates bloquées, autres plateformes, séjour minimum) |
| Nombre de voyageurs | Absent de la recherche ; boutons +/− **en panne** | Filtre « Voyageurs » ; +/− réparés, prix recalculé |
| Tri | Prix, note (côté navigateur) | + `tri=prix_asc|prix_desc|note|recent` dans l'API |
| Détail du prix | « Frais de service 5 % » affichés mais **jamais facturés** | Devis du serveur : nuits, réduction semaine / mois, frais de ménage ; le même calcul fixe la réservation |
| Séjour minimum, réductions, ménage | Absents | Réglés par l'hôte (Modifier l'annonce → Tarifs) |
| Réservation instantanée | Absente | Option de l'hôte : confirmée sans validation |
| Heures d'arrivée / départ, règlement intérieur | Absents | Affichés sur la fiche (« Bon à savoir ») |
| Conditions d'annulation | Absentes ; bouton « Annuler » **factice** | Flexible / modérée / stricte ; montant remboursable affiché avant de confirmer et enregistré |
| Calendrier de l'hôte | Absent | Réservations à venir, dates bloquées / débloquées |
| Synchronisation Airbnb / Booking | Absente | Export iCal (lien secret) + import de leur calendrier, mis à jour chaque heure |
| Réponse de l'hôte aux avis | Absente | « Répondre » sous l'avis, l'auteur est prévenu |
| « Donner une note » | **Factice** (rien n'était envoyé) | Retiré : seuls les vrais avis (séjour terminé) |
| Facture | Numéro inventé, TVA et frais ajoutés, téléphone « XX XX » | Récapitulatif avec les montants enregistrés (n'est pas une facture fiscale) |
| Vérification d'identité à la 1re réservation | Fenêtre **cachée derrière la fiche** : réservation impossible | Affichée au premier plan |

Reste côté plateformes : paiement Mobile Money réel (comptes marchands à ouvrir), remboursement automatique
(dépend du paiement), tarifs par saison / week-end, messages automatiques avant l'arrivée, application mobile.

## Accueil, recherche, pièces d'identité, infrastructures — 12/12/2026

| Sujet | Avant | Maintenant |
|---|---|---|
| Accueil | Carte d'abord ; panneau de filtres chargé ; 4 annonces seulement dans la liste latérale ; photos de stock pour les annonces sans photo | Liste par défaut (dernier choix retenu), barre unique Destination · Arrivée · Départ · Voyageurs, catégories issues des vraies annonces, grandes cartes (« Nouveau » au lieu de 5 étoiles vides, total du séjour si dates), bouton flottant Carte / Liste |
| Recherche par lieu | Clic souris sans effet sur les suggestions ; la liste passait sous les champs du panneau ; taper un lieu vidait la liste ; quartier cherché seulement dans l'adresse | Suggestions depuis REZI (`/api/sig/recherche` : quartiers, communes, villes, infrastructures, sans accents ni casse) puis OpenStreetMap ; choisir un lieu = logements autour (rayon selon le lieu) |
| Pièces d'identité | « Analyse IA » appelée depuis le navigateur sans clé, toujours en échec, validait n'importe quelle image ; pièce jamais envoyée ; « vérifié » stocké dans le navigateur | Envoi au serveur (espace privé), admin prévenu, consultation journalisée, Valider / Refuser avec motif montré à la personne, statut dans le profil |
| Infrastructures sur la carte | Import manuel jamais lancé | Import automatique au démarrage puis mensuel (+ quartiers, villes, villages pour la recherche) |
| Ergonomie (principes Emil Kowalski) | 55 `transition: all`, survols collés au tactile, champs < 16 px (zoom iPhone), pas de « réduire les animations » | Propriétés animées précises, survol réservé à la souris, appui = léger rétrécissement, champs 16 px au tactile, animations coupées si demandé |

## Prochaines étapes, dans l'ordre

1. ~~Faire une offre~~ et ~~Autour du bien~~ : faits (10/12/2026).
2. **Tablette** : mode inspection / relevé terrain (check-list par pièce, photos, hors ligne).
3. Application mobile : 360° et offres.
4. ~~Messagerie : groupes et recherche~~ : faits (11/12/2026).
