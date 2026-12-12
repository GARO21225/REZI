import type { CapacitorConfig } from '@capacitor/cli';

// Application REZI, même système que rzi-camp :
//  - l'interface (le site, index.html) est EMBARQUÉE dans l'APK (dossier www, rempli à la construction) ;
//  - elle se met à jour toute seule depuis le serveur : /mobile/version.json + /mobile/bundle-<version>.zip,
//    publiés à chaque mise à jour du site (nginx/Dockerfile.site). Mode manuel du module
//    @capgo/capacitor-updater : aucun service Capgo, aucune statistique envoyée.
//  - adresse du serveur : variable REZI_URL à la construction (écrite dans index.html).
const config: CapacitorConfig = {
  appId: 'ci.rezi.app',
  appName: 'REZI',
  webDir: 'www',
  backgroundColor: '#0b0f1a',
  plugins: {
    CapacitorUpdater: {
      autoUpdate: false,
      statsUrl: '',
      resetWhenUpdate: true,     // nouvelle APK installée : repartir de son interface
      appReadyTimeout: 15000,    // interface qui ne démarre pas en 15 s : retour à la précédente
    },
  },
  android: {
    allowMixedContent: false,
  },
};

export default config;
