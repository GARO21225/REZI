# Connexion avec Google et Apple

Le site et l'application affichent « Continuer avec Google » et « Continuer avec Apple » **dès que le
serveur connaît les identifiants clients** (variables `GOOGLE_CLIENT_IDS` et `APPLE_CLIENT_IDS` du fichier `.env`).
Ce sont des identifiants **publics** : aucun mot de passe ni clé secrète n'est nécessaire, et Firebase n'est plus utilisé.

Fonctionnement : Google ou Apple remet au navigateur (ou à l'application) un jeton d'identité signé ; le serveur
REZI vérifie la signature avec leurs clés publiques, que le jeton a bien été émis **pour REZI** et que l'email est
vérifié, puis ouvre la session. Un compte REZI existant avec le même email est retrouvé ; sinon il est créé.

## ⚠️ Prérequis : un nom de domaine

Google et Apple **refusent les adresses IP** comme site autorisé (`https://204.168.229.74:8081` ne peut pas être
déclaré). Il faut un nom de domaine (ex. `rezi.ci`) pointé sur le serveur, avec HTTPS. L'application mobile
compilée (Android / iOS) n'en a pas besoin pour Google.

## Google (gratuit, ~10 minutes)

1. https://console.cloud.google.com → créer un projet « REZI ».
2. « API et services » → « Écran de consentement OAuth » : type Externe, nom REZI, email de contact, domaine.
3. « Identifiants » → « Créer des identifiants » → « ID client OAuth » → type **Application Web** :
   - Origines JavaScript autorisées : `https://votre-domaine` (et `https://votre-domaine:8081` si ce port reste utilisé).
4. Copier l'ID client (se termine par `.apps.googleusercontent.com`).
5. (Application Android, plus tard) créer aussi un ID client **Android** (nom du paquet + empreinte SHA-1).
6. Sur le serveur, dans `/opt/stacks/REZI/.env` : `GOOGLE_CLIENT_IDS=<id web>[,<id android>]`, puis
   `docker compose up -d backend`.

## Apple (compte Apple Developer, 99 $/an)

1. https://developer.apple.com/account → « Identifiers » → **App ID** (ex. `ci.rezi.app`) avec « Sign in with Apple ».
2. « Identifiers » → **Services ID** (ex. `ci.rezi.web`) → activer « Sign in with Apple » → Configure :
   domaine `votre-domaine`, Return URL `https://votre-domaine/`.
3. Sur le serveur : `APPLE_CLIENT_IDS=ci.rezi.web[,ci.rezi.app]`, puis `docker compose up -d backend`.

Apple n'envoie le nom de la personne qu'à sa toute première connexion ; l'email peut être une adresse relais
`@privaterelay.appleid.com` (les emails REZI y sont bien transmis).

## Vérifier

`https://votre-domaine/api/auth/fournisseurs` doit renvoyer les identifiants ; les boutons apparaissent alors
dans la fenêtre de connexion du site et dans l'application.
