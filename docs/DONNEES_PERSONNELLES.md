# REZI — Données personnelles

Cadre : loi ivoirienne n° 2013-450 du 19 juin 2013 relative à la protection des données à caractère personnel ; autorité de contrôle : ARTCI. Ce document décrit ce que fait l'application ; il ne remplace ni la déclaration auprès de l'ARTCI ni l'avis d'un juriste.

## Données traitées

| Donnée | Pourquoi | Conservation |
|---|---|---|
| Nom, prénom, email, téléphone | compte, contact entre client et propriétaire | durée du compte |
| Mot de passe | connexion | jamais stocké en clair (bcrypt) |
| Codes de vérification | inscription, réinitialisation | empreinte seulement, valable 10 min |
| Réservations, paiements (numéro Mobile Money, montants) | exécution du service, comptabilité | conservés après suppression du compte, rattachés à « Compte supprimé » |
| Messages, avis | échanges, confiance | messages effacés (« [message supprimé] ») à la suppression du compte ; avis conservés anonymisés |
| Jeton de notification de l'appareil | notifications push | effacé à la déconnexion des notifications ou à la suppression du compte |
| Adresse IP | sécurité (limitation des tentatives, journal d'audit) | traces de limitation : 2 jours ; journal d'audit : durée à fixer (recommandé : 1 an) |

Aucune donnée bancaire (carte) n'est collectée : le paiement est fait chez l'opérateur Mobile Money.

## Droits des personnes (dans l'application)

- **Accès / portabilité** : `GET /api/users/me/export` — toutes les données du compte en JSON.
- **Rectification** : `PUT /api/auth/me` (nom, prénom, téléphone).
- **Effacement** : `POST /api/users/me/supprimer` (mot de passe demandé) — anonymisation du compte, connexion impossible, annonces retirées ; l'historique comptable est conservé sans identité.

## À compléter par l'exploitant

- Déclaration / demande d'autorisation auprès de l'ARTCI.
- Mentions légales et politique de confidentialité affichées dans l'application (responsable du traitement, contact, durées ci-dessus).
- Durée de conservation du journal d'audit et des sauvegardes (les sauvegardes mensuelles sont gardées sans limite par `backup/backup.sh`).
