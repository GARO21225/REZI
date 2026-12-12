# Application mobile REZI (Android)

**Même système que rzi-camp — une seule interface** : le site (`index.html`) est embarqué dans l'APK et se
**met à jour tout seul** depuis le serveur. À chaque mise à jour du site (`docker compose up -d --build`), le
serveur publie `/mobile/version.json` + `/mobile/bundle-<version>.zip` ; l'application télécharge la version
plus récente en arrière-plan et l'applique au prochain retour dans l'appli (ou tout de suite : Mon profil →
Application → « Installer maintenant »). Si une nouvelle interface ne démarre pas, l'appli revient seule à la
précédente.

Une nouvelle APK n'est nécessaire que si l'enveloppe change (nom, icône, permissions, nouveau module natif,
adresse du serveur). Dans ce cas, mettre dans `mobile/natif-min.json` le numéro de build de cette APK : les
anciennes applis ne reçoivent plus d'interface et invitent à installer la nouvelle.

## Télécharger l'APK

https://<serveur>:8081/telecharger/android (renvoie vers https://github.com/GARO21225/REZI/releases/latest/download/REZI.apk)

Construite automatiquement par GitHub (`.github/workflows/android.yml`) à chaque modification de `mobile/`
sur `main`, ou à la demande (onglet Actions → « Android — APK REZI » → Run workflow).

Sur le téléphone : ouvrir le lien, télécharger, autoriser « Installer des applications inconnues » pour le
navigateur, installer.

## Signature (pour que les nouvelles APK s'installent par-dessus l'ancienne)

Sans configuration, chaque construction a sa propre clé : une nouvelle APK demande de désinstaller
l'ancienne. Pour une clé définitive : créer une fois une clé et la mettre dans les secrets du dépôt
(Settings → Secrets → Actions) :
- `REZI_KEYSTORE_B64` : le fichier .jks en base64 (`base64 -w0 rezi.jks`)
- `REZI_KEY_PASSWORD` : son mot de passe (alias `rezi`)

```bash
keytool -genkey -v -keystore rezi.jks -alias rezi -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=REZI, C=CI"
```

Ne jamais mettre la clé dans le dépôt.

## Adresse du serveur

Variable `REZI_URL` du workflow (par défaut `https://204.168.229.74:8081`). Le certificat HTTPS du
serveur doit être valide (Let's Encrypt, voir docs/HTTPS.md) : Android refuse un certificat invalide.
