# Application mobile REZI (Android)

**Une seule interface** : l'application affiche le site du serveur REZI (comme rzi-camp). Toute modification
du site (`index.html`) est visible dans l'application dès que le serveur est mis à jour — pas besoin de
réinstaller l'APK. Une nouvelle APK n'est nécessaire que si l'enveloppe elle-même change (nom, icône,
permissions, adresse du serveur).

## Télécharger l'APK

https://github.com/GARO21225/REZI/releases/latest/download/REZI.apk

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
