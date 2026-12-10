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


def test_documentation_desactivable(client, settings):
    # en test (ENV=test) la documentation reste disponible ; en production elle est coupée (voir test_config)
    assert client.get("/openapi.json").status_code == 200


def test_visite_360_d_une_residence(client):
    """La fiche d'une résidence (séjour) expose ses visites 360° ; son propriétaire les dépose sur le bien lié."""
    from conftest import creer_utilisateur, creer_residence, PNG
    _, proprio = creer_utilisateur(email="proprio@x.ci", role="proprietaire")
    _, autre = creer_utilisateur(email="autre@x.ci")
    rid = creer_residence(client, proprio)
    fiche = client.get(f"/api/residences/{rid}").json()
    assert fiche["bien_id"] and fiche["visites_360"] == [] and fiche["modele_3d_url"] is None
    envoi = lambda h, piece: client.post(f"/api/biens/{fiche['bien_id']}/medias", headers=h,
                                         data={"type": "visite_360", "piece": piece}, files={"fichier": ("p.png", PNG, "image/png")})
    assert envoi(autre, "Salon").status_code == 403          # seul le propriétaire
    assert envoi(proprio, "Salon").status_code == 200
    assert envoi(proprio, "Chambre").status_code == 200
    fiche = client.get(f"/api/residences/{rid}").json()      # lecture publique
    assert [v["piece"] for v in fiche["visites_360"]] == ["Salon", "Chambre"]
    assert all(v["url"].startswith("/uploads/") and v["liens"] == [] for v in fiche["visites_360"])
