from conftest import creer_utilisateur, creer_residence, PNG


def test_creation_residence_sur_base_migree(client):
    _, h = creer_utilisateur()
    rid = creer_residence(client, h)
    r = client.get(f"/api/residences/{rid}").json()
    assert r["photo_facade_url"].endswith(".png") and "/uploads/photos/" in r["photo_facade_url"]


def test_fichier_deguise_refuse(client):
    _, h = creer_utilisateur()
    r = client.post("/api/residences/", headers=h, data=dict(titre="t", adresse="a", latitude="5", longitude="-4",
                    type_logement="studio", prix_par_nuit="1000"),
                    files={"photo_facade": ("x.png", b"<script>alert(1)</script>", "image/png")})
    assert r.status_code == 400


def test_fichier_trop_gros_refuse(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_MAX_MO", 1)
    _, h = creer_utilisateur()
    r = client.post("/api/residences/", headers=h, data=dict(titre="t", adresse="a", latitude="5", longitude="-4",
                    type_logement="studio", prix_par_nuit="1000"),
                    files={"photo_facade": ("x.png", PNG + b"\0" * (2 * 1024 * 1024), "image/png")})
    assert r.status_code == 413


def test_uploads_nosniff(client):
    _, h = creer_utilisateur()
    rid = creer_residence(client, h)
    url = client.get(f"/api/residences/{rid}").json()["photo_facade_url"]
    r = client.get(url[url.index("/uploads/"):])
    assert r.status_code == 200 and r.headers["x-content-type-options"] == "nosniff"


def test_avis_lisibles(client):
    _, proprio = creer_utilisateur(email="p@rezi.ci")
    rid = creer_residence(client, proprio)
    _, h = creer_utilisateur(email="v@rezi.ci", prenom="Yao", nom="Kouassi")
    assert client.post(f"/api/reservations/residences/{rid}/avis", headers=h, json={"note": 4, "texte": "Bien"}).status_code == 200
    avis = client.get(f"/api/reservations/residences/{rid}/avis")
    assert avis.status_code == 200 and avis.json()[0]["auteur"] == "Yao K."


def test_documentation_desactivable(client, settings):
    # en test (ENV=test) la documentation reste disponible ; en production elle est coupée (voir test_config)
    assert client.get("/openapi.json").status_code == 200
