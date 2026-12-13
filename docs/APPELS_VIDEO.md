# REZI — Appels audio et vidéo intégrés

Dans une conversation à deux (hôte ↔ voyageur, agence ↔ client), boutons **📞** (audio) et **🎥** (vidéo) en
haut de la conversation : l'autre personne voit un écran d'appel avec sonnerie, **Décrocher** / **Refuser**,
où qu'elle soit dans REZI (site ou application). Pendant l'appel : couper le micro, couper la caméra, changer de
caméra (avant / arrière), raccrocher. Chaque appel laisse une trace dans la conversation (« 📞 Appel vidéo ·
3 min 12 s », « Appel manqué », « Appel refusé »). Pour un groupe : 🎥 ouvre la visioconférence Jitsi.

## Comment ça marche (aucun service extérieur, aucun abonnement)

- **WebRTC** (standard ouvert des navigateurs) : le son et l'image passent DIRECTEMENT entre les deux appareils,
  chiffrés (DTLS-SRTP). REZI ne voit pas le contenu des appels.
- **Mise en relation** : par la connexion temps réel de la messagerie (`/api/messages/ws`), relayée uniquement
  entre les deux participants de la conversation (`backend/routers/appels.py`).
- **Relais coturn** (BSD-3, service `turn` du `docker-compose.yml`) : utilisé seulement quand deux réseaux
  (souvent mobiles) empêchent la connexion directe. Le flux reste chiffré de bout en bout. Identifiants
  temporaires (1 h) ; le secret est généré tout seul au premier démarrage (volume `turn_secret`) ; adresses
  internes du serveur interdites comme destination.

## Installation sur le serveur

```bash
cd /opt/stacks/REZI && git checkout main && git pull
docker compose up -d --build
```

**Pare-feu** : si un pare-feu est actif (pare-feu Hetzner dans la console, ou `ufw`), autoriser en entrée :
- `3478` en **TCP et UDP** (relais) ;
- `49160-49200` en **UDP** (flux relayés).

Avec `ufw` : `sudo ufw allow 3478 && sudo ufw allow 49160:49200/udp`.

Vérifier que le relais tourne : `docker compose logs turn | tail -5` (doit afficher « listener opened »).

## Application Android

Une nouvelle APK déclare le micro (`RECORD_AUDIO`) en plus de la caméra : à réinstaller une fois depuis
`/telecharger/android`. Avec l'ancienne APK, l'appel affiche « Autorisez le micro… » au lieu de planter.

## Limites connues

- Appels à deux uniquement (les groupes passent par la visioconférence Jitsi).
- Une personne hors ligne reçoit une notification ; l'appel sonne 45 s puis devient « manqué ».
- Pas de sonnerie quand l'application est complètement fermée (nécessiterait des notifications natives Firebase,
  non configurées) : la notification d'appel s'affiche à la réouverture.
