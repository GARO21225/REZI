import type { CapacitorConfig } from '@capacitor/cli';

// Application REZI = le SITE du serveur affiché dans une application (comme rzi-camp) :
// toute modification du site est visible dans l'application dès sa mise en ligne, sans
// réinstaller l'APK. Adresse du serveur : variable REZI_URL au moment de la construction.
const url = process.env.REZI_URL || 'https://204.168.229.74:8081';

const config: CapacitorConfig = {
  appId: 'ci.rezi.app',
  appName: 'REZI',
  webDir: 'www',               // page affichée seulement si le serveur est injoignable
  backgroundColor: '#0b0f1a',
  server: {
    url,
    cleartext: url.startsWith('http://'),
    errorPath: 'hors-ligne.html',
  },
  android: {
    allowMixedContent: false,
  },
};

export default config;
