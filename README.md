# 🏠 PCR ou Loger

Application de réservation géolocalisée multi-plateforme — style Booking.com adapté à la Côte d'Ivoire.

---

## 🚀 Lancement rapide avec Docker

```bash
git clone <repo>
cd pcr-ou-loger
docker-compose up --build
```

Accès :
- **Frontend** : http://localhost:3000
- **API Backend** : http://localhost:8000
- **Documentation API** : http://localhost:8000/docs

---

## 🗂️ Architecture

```
pcr-ou-loger/
├── backend/
│   ├── main.py               # FastAPI app
│   ├── database.py           # SQLAlchemy + PostGIS
│   ├── models/
│   │   ├── user.py           # Modèle Utilisateur (usager/propriétaire)
│   │   ├── residence.py      # Modèle Résidence + géométrie PostGIS
│   │   └── reservation.py    # Modèle Réservation
│   ├── routers/
│   │   ├── auth.py           # Inscription, connexion JWT
│   │   ├── residences.py     # CRUD résidences + recherche géospatiale
│   │   ├── reservations.py   # Réservations + avis
│   │   └── users.py          # Gestion utilisateurs
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   └── index.html            # SPA complète (carte Leaflet + UI)
├── docker-compose.yml
└── nginx.conf
```

---

## ⚙️ Stack technique

| Couche | Technologie |
|--------|------------|
| Backend | FastAPI (Python 3.11) |
| Base de données | PostgreSQL 16 + PostGIS 3.4 |
| Géospatial | GeoAlchemy2, GeoPy, OSRM (itinéraires) |
| Auth | JWT (PyJWT + bcrypt) |
| Cartographie | Leaflet.js + CartoDB Dark tiles |
| Frontend | HTML/CSS/JS (SPA) + Leaflet |
| Déploiement | Docker + Nginx |

---

## 📱 Publication mobile (PWA + App Store)

### Option 1 : PWA (recommandé, rapide)
Ajoutez dans `frontend/index.html` :
```html
<link rel="manifest" href="/manifest.json">
<meta name="theme-color" content="#0b0f1a">
```
Créez `frontend/manifest.json` :
```json
{
  "name": "PCR ou Loger",
  "short_name": "PCR Loger",
  "start_url": "/",
  "display": "standalone",
  "background_color": "#0b0f1a",
  "theme_color": "#f5a623",
  "icons": [{"src": "icon-512.png", "sizes": "512x512", "type": "image/png"}]
}
```

### Option 2 : Wrapper natif (Capacitor)
```bash
npm install @capacitor/core @capacitor/cli
npx cap init "PCR ou Loger" "com.pcr.loger"
npx cap add android
npx cap add ios
npx cap sync
npx cap open android   # → Android Studio → Google Play
npx cap open ios       # → Xcode → App Store
```

---

## 🔑 Variables d'environnement

Voir [`.env.example`](.env.example) (copier en `.env` à la racine, jamais commité). `SECRET_KEY` est obligatoire en production : sans elle, le backend refuse de démarrer.

## 🧪 Tests

```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt
REZI_TEST_PG=postgresql://postgres:postgres@localhost:5432/postgres pytest -q
```

Les tests tournent sur un vrai PostgreSQL (bases jetables créées puis supprimées). La CI (`.github/workflows/ci.yml`) les lance à chaque PR.

## 💼 Espace agence et REZI Luxury 360

L'espace professionnel (tableau de bord, biens et mandats, demandes du site, clients, affaires, ventes,
gestion locative, patrimoine, carte, membres) est **dans le site** : compte → « Espace agence ».
L'ancienne adresse `/pro/` y renvoie. Le dossier `web/` ne sert plus que la vitrine **Luxury 360**
(`/pro/luxe/<id>`), expérience premium volontairement distincte.


En production, Luxury 360 est servie par le MÊME serveur que tout REZI, sur le port 8081 :
`https://<serveur>:8081/pro/luxe/<id>` (nginx, conteneur `frontend`). Aucun autre port à ouvrir.

Développement sur un poste seulement (le 5173 est le port du serveur de développement Vite, jamais utilisé
sur le serveur) :

```bash
cd web
npm install
npm run dev        # poste de développement : http://localhost:5173/pro/luxe/<id>
npm run build && npx vitest run
```

## 📑 Audit et feuille de route

Voir [`docs/audit/`](docs/audit/) : audit technique, sécurité, matrice des API, backlog priorisé et corrections réalisées.

## 📋 Fonctionnalités implémentées

- ✅ Carte interactive Leaflet.js (thème sombre)
- ✅ Marqueurs de prix dynamiques sur la carte
- ✅ Géolocalisation utilisateur + calcul distance
- ✅ Itinéraires via OSRM (Open Source Routing Machine)
- ✅ Filtres : type, prix, disponibilité, recherche textuelle
- ✅ Comptes Usager / Propriétaire avec JWT
- ⏳ Pièces justificatives : champs prévus, envoi et validation pas encore implémentés
- ✅ Ajout résidence avec photo façade obligatoire + photos multiples
- ✅ Réservation avec calcul prix automatique
- ✅ Détection conflits de réservations
- ✅ Avis / notations post-séjour
- ⏳ Recherche géospatiale PostGIS : prévue (aujourd’hui distance calculée côté API, filtre de rayon non appliqué)
- ✅ Mode démo (fonctionne sans backend)
- ✅ Responsive desktop/tablette/mobile

---

## 🛡️ Sécurité

- Mots de passe hachés (bcrypt), codes de vérification à usage unique stockés hachés en base
- Configuration et secrets uniquement par variables d'environnement
- Paiements : confirmation uniquement par l'opérateur (webhook authentifié ou vérification serveur), simulation interdite en production
- Détail et points restants : [`docs/audit/REZI_SECURITE.md`](docs/audit/REZI_SECURITE.md)
