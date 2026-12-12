import json

import pytest

from conftest import creer_utilisateur

# Petit quartier fictif DE TEST autour de (5.37, -3.96) : sert uniquement aux tests automatiques
ZONE = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"name": "Quartier test", "type": "quartier"},
     "geometry": {"type": "Polygon", "coordinates": [[[-3.97, 5.36], [-3.95, 5.36], [-3.95, 5.38], [-3.97, 5.38], [-3.97, 5.36]]]}},
    {"type": "Feature", "properties": {"name": "Bas-fond test", "type": "zone_inondable"},
     "geometry": {"type": "Polygon", "coordinates": [[[-3.961, 5.369], [-3.959, 5.369], [-3.959, 5.371], [-3.961, 5.371], [-3.961, 5.369]]]}},
    {"type": "Feature", "properties": {"name": "Mauvaise"}, "geometry": {"type": "Point", "coordinates": [0, 0]}},
]}
KML = b"""<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>
<Placemark><name>Ecole test A</name><Point><coordinates>-3.958,5.371</coordinates></Point></Placemark>
<Placemark><name>Ecole test B</name><Point><coordinates>-3.90,5.40</coordinates></Point></Placemark>
</Document></kml>"""


@pytest.fixture
def carte(client):
    _, admin = creer_utilisateur(email="admin@rezi.ci", role="admin")
    _, agent = creer_utilisateur(email="agent@x.ci")
    org = client.post("/api/organisations/", headers=agent, json={"nom": "Agence"}).json()["id"]
    b = client.post("/api/biens/", headers=agent, json={"titre": "Maison test", "type_bien": "maison", "mode": "vente",
                                                         "prix_vente": "50000000", "latitude": 5.37, "longitude": -3.96,
                                                         "organisation_id": org}).json()
    client.post(f"/api/biens/{b['id']}/statut", headers=agent, json={"statut": "disponible"})
    return admin, agent, org, b["id"]


def _importer(client, h, couche, nom, contenu, **form):
    return client.post("/api/sig/import", headers=h, data={"couche": couche, "source": "Jeu de test automatique", **form},
                       files={"fichier": (nom, contenu, "application/octet-stream")})


def test_import_export_et_environnement(client, carte):
    admin, agent, org, bien = carte
    assert _importer(client, agent, "zones", "z.geojson", json.dumps(ZONE)).status_code == 403   # couche publique : admin
    r = _importer(client, admin, "zones", "z.geojson", json.dumps(ZONE)).json()
    assert r["crees"] == 2 and r["rejetees"][0]["index"] == 2
    r = _importer(client, admin, "poi", "ecoles.kml", KML, type_ou_categorie="ecole").json()
    assert r["crees"] == 2
    env = client.get(f"/api/sig/biens/{bien}/environnement?rayon_m=1000").json()
    assert {z["nom"] for z in env["zones"]} == {"Quartier test", "Bas-fond test"}
    assert env["alertes"] == ["Bas-fond test"]
    assert env["plus_proches"]["ecole"]["nom"] == "Ecole test A" and 200 < env["plus_proches"]["ecole"]["distance_m"] < 300
    assert [p["nom"] for p in env["points_interet"]["ecole"]] == ["Ecole test A"]         # B est à ~7 km
    geo = client.get("/api/sig/export?couche=zones").json()
    assert len(geo["features"]) == 2 and geo["features"][0]["properties"]["source"] == "Jeu de test automatique"
    kml = client.get("/api/sig/export?couche=biens&format=kml")
    assert kml.headers["content-type"].startswith("application/vnd.google-earth.kml+xml") and b"Maison test" in kml.content
    # aller-retour : le KML exporté se réimporte
    reimport = _importer(client, admin, "poi", "biens.kml", kml.content, type_ou_categorie="autre").json()
    assert reimport["crees"] == 1


def test_couches_d_organisation_privees(client, carte):
    admin, agent, org, bien = carte
    r = _importer(client, agent, "zones", "z.geojson", json.dumps(ZONE), organisation_id=str(org), type_ou_categorie="perimetre_projet").json()
    assert r["crees"] == 2
    _, autre = creer_utilisateur(email="autre@x.ci")
    assert client.get("/api/sig/export?couche=zones", headers=autre).json()["features"] == []
    assert len(client.get("/api/sig/export?couche=zones", headers=agent).json()["features"]) == 2
    assert client.get("/api/sig/export?couche=parcelles").status_code == 401



def test_couches_de_l_agence_visibles_sur_ses_biens_seulement(client, carte):
    """Une couche privée de l'agence décrit ses annonces : visible sur SES biens (même sans compte), nulle part ailleurs."""
    admin, agent, org, bien = carte
    assert _importer(client, agent, "poi", "ecoles.kml", KML, organisation_id=str(org), type_ou_categorie="ecole").json()["crees"] == 2
    env = client.get(f"/api/sig/biens/{bien}/environnement?rayon_m=1000").json()          # visiteur sans compte
    assert env["plus_proches"]["ecole"]["nom"] == "Ecole test A"
    assert client.get("/api/sig/export?couche=poi").json()["features"] == []               # export public : rien
    _, autre = creer_utilisateur(email="autre@y.ci")
    org2 = client.post("/api/organisations/", headers=autre, json={"nom": "Autre agence"}).json()["id"]
    b2 = client.post("/api/biens/", headers=autre, json={"titre": "Voisin", "type_bien": "maison", "mode": "vente", "prix_vente": "1",
                                                         "latitude": 5.3705, "longitude": -3.9605, "organisation_id": org2}).json()["id"]
    client.post(f"/api/biens/{b2}/statut", headers=autre, json={"statut": "disponible"})
    assert client.get(f"/api/sig/biens/{b2}/environnement?rayon_m=1000").json()["points_interet"] == {}   # bien d'une autre agence


def test_import_parcelles_et_securite(client, carte):
    admin, agent, org, bien = carte
    parcelles = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"reference_cadastrale": "LOT 12 ILOT 3"},
                 "geometry": ZONE["features"][1]["geometry"]}]}
    assert _importer(client, agent, "parcelles", "p.json", json.dumps(parcelles), organisation_id=str(org)).json()["crees"] == 1
    exp = client.get("/api/sig/export?couche=parcelles", headers=agent).json()["features"]
    assert exp[0]["properties"]["reference_cadastrale"] == "LOT 12 ILOT 3" and exp[0]["geometry"]["type"] == "MultiPolygon"
    # KML piégé (entité externe) : refusé sans rien lire sur le serveur
    piege = b'<?xml version="1.0"?><!DOCTYPE k [<!ENTITY x SYSTEM "file:///etc/passwd">]><kml xmlns="http://www.opengis.net/kml/2.2"><Placemark><name>&x;</name></Placemark></kml>'
    assert _importer(client, admin, "poi", "p.kml", piege).status_code == 400
    assert _importer(client, admin, "poi", "p.txt", b"x").status_code == 400
    assert _importer(client, admin, "poi", "p.json", b"{}").status_code == 400


def test_mesure_de_distance(client):
    r = client.get("/api/sig/distance?de=5.3197,-4.0167&a=5.36,-3.98").json()   # Plateau → Cocody
    assert 5500 < r["distance_m"] < 6500
    assert client.get("/api/sig/distance?de=95,0&a=0,0").status_code == 400


# Réponse Overpass DE TEST (format réel de l'API, contenu inventé pour le test uniquement)
OVERPASS_TEST = {"elements": [
    {"type": "node", "id": 1, "lat": 5.3712, "lon": -3.9585, "tags": {"amenity": "school", "name": "Ecole test OSM"}},
    {"type": "way", "id": 2, "center": {"lat": 5.3690, "lon": -3.9610}, "tags": {"amenity": "pharmacy"}},
    {"type": "node", "id": 3, "lat": 5.3800, "lon": -3.9500, "tags": {"healthcare": "clinic", "name:fr": "Clinique test", "name": "Test clinic"}},
    {"type": "node", "id": 4, "lat": 5.37, "lon": -3.96, "tags": {"amenity": "bench"}},                # non retenu
    {"type": "relation", "id": 5, "tags": {"amenity": "hospital", "name": "Sans coordonnées"}},     # ignoré
]}


def test_import_osm_carte_des_infrastructures_et_autour(client, carte):
    from database import SessionLocal
    from modules.sig import osm
    admin, agent, org, bien = carte
    db = SessionLocal()
    try:
        assert osm.importer(db, OVERPASS_TEST["elements"]) == {"ajoutes": 3, "deja_presents": 0, "ignores": 2}
        assert osm.importer(db, OVERPASS_TEST["elements"]) == {"ajoutes": 0, "deja_presents": 3, "ignores": 2}   # ré-exécutable
    finally:
        db.close()
    # carte : filtre par catégorie et par emprise, source affichée
    sante = client.get("/api/sig/export?couche=poi&categories=sante&bbox=-3.97,5.36,-3.94,5.39").json()["features"]
    assert sorted(f["properties"]["nom"] for f in sante) == ["Clinique test", "Pharmacie"]
    assert {f["properties"]["source"] for f in sante} == {osm.SOURCE_OSM}
    assert client.get("/api/sig/export?couche=poi&categories=sante&bbox=0,0,1,1").json()["features"] == []
    # autour d'un point (résidences) et d'un bien : coordonnées et distances pour la mini-carte
    a = client.get("/api/sig/autour?lat=5.37&lng=-3.96&rayon_m=1500").json()
    assert a["plus_proches"]["ecole"]["nom"] == "Ecole test OSM" and abs(a["plus_proches"]["ecole"]["lat"] - 5.3712) < 1e-6
    assert a["plus_proches"]["sante"]["nom"] == "Pharmacie" and a["plus_proches"]["sante"]["distance_m"] < 200
    env = client.get(f"/api/sig/biens/{bien}/environnement?rayon_m=1500").json()
    assert env["plus_proches"]["ecole"]["lng"] == -3.9585 and env["plus_proches"]["ecole"]["source"] == osm.SOURCE_OSM
    assert client.get("/api/sig/autour?lat=95&lng=0").status_code == 400


def test_recherche_de_lieux_sans_accents_ni_casse(client):
    """« cocody » trouve le quartier des annonces et les infrastructures ; « bouake » trouve « Bouaké »."""
    from conftest import creer_utilisateur, creer_residence
    from database import SessionLocal
    from modules.sig import osm
    from models.residence import Residence
    _, h = creer_utilisateur(email="h@rezi.ci", role="proprietaire")
    rid = creer_residence(client, h, titre="Studio Riviera")
    db = SessionLocal()
    r = db.query(Residence).get(rid); r.quartier, r.commune = "Riviera Palmeraie", "Cocody"; db.commit()
    osm.importer(db, [
        {"type": "node", "id": 1, "lat": 5.35, "lon": -3.97, "tags": {"amenity": "hospital", "name": "CHU de Cocody"}},
        {"type": "node", "id": 2, "lat": 7.69, "lon": -5.03, "tags": {"place": "city", "name": "Bouaké"}},
        {"type": "node", "id": 3, "lat": 5.3, "lon": -4.0, "tags": {"place": "suburb"}},          # sans nom : ignoré
    ])
    db.close()
    noms = [(x["nom"], x["type"]) for x in client.get("/api/sig/recherche?q=COCODY").json()]
    assert ("Cocody", "commune") in noms and ("CHU de Cocody", "poi") in noms
    assert noms.index(("Cocody", "commune")) < noms.index(("CHU de Cocody", "poi"))     # les lieux d'abord
    assert [x["nom"] for x in client.get("/api/sig/recherche?q=bouake").json()] == ["Bouaké"]
    assert client.get("/api/sig/recherche?q=palmeraie").json()[0]["type"] == "quartier"
    # les noms de lieux ne sont pas des infrastructures
    autour = client.get("/api/sig/autour?lat=7.69&lng=-5.03&rayon_m=2000").json()
    assert "quartier" not in autour["points_interet"]
    assert all(f["properties"]["categorie"] != "quartier" for f in client.get("/api/sig/export?couche=poi").json()["features"])
