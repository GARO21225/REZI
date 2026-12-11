import pytest
import sqlalchemy as sa

from conftest import creer_utilisateur, creer_residence, PNG, alembic_upgrade, creer_base, supprimer_base, _SUFFIXE

PDF = b"%PDF-1.4\n" + b"0" * 100


@pytest.fixture
def agence(client):
    """Agence avec un responsable et un agent."""
    _, resp = creer_utilisateur(email="resp@agence.ci", prenom="Rita")
    _, agent = creer_utilisateur(email="agent@agence.ci", prenom="Ali")
    org = client.post("/api/organisations/", headers=resp, json={"nom": "Agence Lagune", "type": "agence", "ville": "Abidjan"}).json()
    assert org["mon_role"] == "responsable"
    assert client.post(f"/api/organisations/{org['id']}/membres", headers=resp,
                       json={"email": "agent@agence.ci", "role": "agent"}).status_code == 200
    return org["id"], resp, agent


def _bien(client, h, org_id=None, **kw):
    corps = {"titre": "Villa 5 pièces Riviera", "type_bien": "villa", "mode": "vente", "prix_vente": "150000000",
             "nb_chambres": 4, "ville": "Abidjan", "quartier": "Riviera 3", "latitude": 5.37, "longitude": -3.96,
             "organisation_id": org_id, **kw}
    r = client.post("/api/biens/", headers=h, json=corps)
    assert r.status_code == 200, r.text
    return r.json()


def test_organisation_et_droits(client, agence):
    org_id, resp, agent = agence
    _, inconnu = creer_utilisateur(email="x@x.ci")
    membres = client.get(f"/api/organisations/{org_id}/membres", headers=agent).json()
    assert {m["email"]: m["role"] for m in membres} == {"resp@agence.ci": "responsable", "agent@agence.ci": "agent"}
    assert client.get(f"/api/organisations/{org_id}", headers=inconnu).status_code == 403
    assert client.post(f"/api/organisations/{org_id}/membres", headers=agent, json={"email": "x@x.ci"}).status_code == 403
    assert client.post(f"/api/organisations/{org_id}/membres", headers=resp, json={"email": "personne@x.ci"}).status_code == 404
    resp_id = [m for m in membres if m["role"] == "responsable"][0]["id"]
    assert client.delete(f"/api/organisations/{org_id}/membres/{resp_id}", headers=resp).status_code == 400


def test_cycle_de_vie_d_un_bien(client, agence):
    org_id, resp, agent = agence
    b = _bien(client, agent, org_id)
    assert b["reference"].startswith("RZ-") and b["statut"] == "brouillon" and b["peut_modifier"]
    # brouillon invisible du public, visible des membres
    assert client.get(f"/api/biens/{b['id']}").status_code == 404
    assert client.get(f"/api/biens/{b['id']}", headers=resp).json()["peut_modifier"] is True
    assert client.get("/api/biens/").json() == []
    assert [x["id"] for x in client.get("/api/biens/?mes_biens=true", headers=resp).json()] == [b["id"]]
    _, autre = creer_utilisateur(email="o@x.ci")
    assert client.post(f"/api/biens/{b['id']}/statut", headers=autre, json={"statut": "disponible"}).status_code == 403
    assert client.post(f"/api/biens/{b['id']}/statut", headers=agent, json={"statut": "publie"}).status_code == 400
    assert client.post(f"/api/biens/{b['id']}/statut", headers=agent, json={"statut": "disponible"}).status_code == 200
    public = client.get(f"/api/biens/{b['id']}").json()
    assert public["peut_modifier"] is False and public["prix_vente"] == 150000000
    # recherche : mode, prix, chambres, rayon
    assert len(client.get("/api/biens/?mode=vente&prix_max=200000000&chambres_min=3").json()) == 1
    assert client.get("/api/biens/?mode=location").json() == []
    r = client.get("/api/biens/?lat=5.37&lng=-3.96&rayon_km=2").json()
    assert r[0]["distance_km"] == 0.0
    assert client.get("/api/biens/?lat=7.69&lng=-5.03&rayon_km=20").json() == []
    assert client.get(f"/api/biens/?q={b['reference'].lower()}").json()[0]["id"] == b["id"]
    # archivage : plus visible dans la recherche
    assert client.delete(f"/api/biens/{b['id']}", headers=agent).status_code == 200
    assert client.get("/api/biens/").json() == []


def test_validation_des_champs(client):
    _, h = creer_utilisateur()
    assert client.post("/api/biens/", headers=h, json={"titre": "X", "type_bien": "villa"}).status_code == 422
    assert client.post("/api/biens/", headers=h, json={"titre": "Villa", "type_bien": "chateau"}).status_code == 422
    assert client.post("/api/biens/", headers=h, json={"titre": "Villa", "type_bien": "villa", "prix_vente": "-1"}).status_code == 422
    assert client.post("/api/biens/", headers=h, json={"titre": "Villa", "type_bien": "villa", "visite_360_url": "javascript:alert(1)"}).status_code == 422
    assert client.post("/api/biens/", headers=h, json={"titre": "Villa", "type_bien": "villa", "organisation_id": 999}).status_code == 404
    b = client.post("/api/biens/", headers=h, json={"titre": "Villa", "type_bien": "villa"}).json()
    assert client.post(f"/api/biens/{b['id']}/statut", headers=h, json={"statut": "disponible"}).status_code == 400   # sans prix


def test_medias_documents_prives_et_mandat(client, agence):
    org_id, resp, agent = agence
    b = _bien(client, agent, org_id)
    client.post(f"/api/biens/{b['id']}/statut", headers=agent, json={"statut": "disponible"})
    m = client.post(f"/api/biens/{b['id']}/medias", headers=agent, data={"type": "photo", "piece": "Salon"},
                    files={"fichier": ("s.png", PNG, "image/png")})
    assert m.status_code == 200 and m.json()["url"].startswith("/uploads/photos/")
    assert client.post(f"/api/biens/{b['id']}/medias", headers=agent, data={"type": "visite_360", "url": "https://tour.example/1"}).status_code == 200
    assert [x["type"] for x in client.get(f"/api/biens/{b['id']}").json()["medias"]] == ["photo", "visite_360"]
    # document privé (titre foncier) : invisible du public, téléchargeable par l'agence
    d = client.post(f"/api/biens/{b['id']}/documents", headers=agent, data={"type": "titre_foncier", "nom": "TF 1234"},
                    files={"fichier": ("tf.pdf", PDF, "application/pdf")}).json()
    plan = client.post(f"/api/biens/{b['id']}/documents", headers=agent, data={"type": "plan_cadastral", "nom": "Plan", "public": "true"},
                       files={"fichier": ("p.pdf", PDF, "application/pdf")}).json()
    assert [x["id"] for x in client.get(f"/api/biens/{b['id']}/documents").json()] == [plan["id"]]
    assert client.get(f"/api/biens/{b['id']}/documents/{d['id']}/fichier").status_code == 404
    f = client.get(f"/api/biens/{b['id']}/documents/{d['id']}/fichier", headers=resp)
    assert f.status_code == 200 and f.content == PDF and "no-store" in f.headers["cache-control"]
    assert client.get(f"/api/biens/{b['id']}/documents/{plan['id']}/fichier").status_code == 200
    # aucun chemin public ne mène aux documents privés
    assert client.get("/uploads/prive/").status_code == 404
    # mandat exclusif : un seul actif
    mand = {"organisation_id": org_id, "type": "exclusif", "date_debut": "2026-12-01", "commission_pct": "5"}
    assert client.post(f"/api/biens/{b['id']}/mandats", headers=agent, json=mand).status_code == 200
    assert client.post(f"/api/biens/{b['id']}/mandats", headers=agent, json=mand).status_code == 400
    assert client.get(f"/api/biens/{b['id']}", headers=agent).json()["statut"] == "sous_mandat"


def test_structure_parcelle_batiment_lots(client, agence):
    org_id, resp, agent = agence
    carre = {"type": "Polygon", "coordinates": [[[-3.96, 5.37], [-3.959, 5.37], [-3.959, 5.371], [-3.96, 5.371], [-3.96, 5.37]]]}
    p = client.post("/api/biens/structure/parcelles", headers=agent,
                    json={"organisation_id": org_id, "numero_titre_foncier": "TF 1234", "geometrie": carre}).json()
    assert p["geometrie"]["type"] == "MultiPolygon" and 12000 < p["surface_calculee_m2"] < 12500   # ~111 m × 110 m
    assert client.post("/api/biens/structure/parcelles", headers=agent, json={"geometrie": {"type": "Point", "coordinates": [0, 0]}}).status_code == 400
    _, inconnu = creer_utilisateur(email="x@x.ci")
    assert client.get(f"/api/biens/structure/parcelles/{p['id']}", headers=inconnu).status_code == 404
    bat = client.post("/api/biens/structure/batiments", headers=agent,
                      json={"organisation_id": org_id, "parcelle_id": p["id"], "nom": "Résidence Les Palmiers", "nb_niveaux": 3}).json()
    rdc = client.post(f"/api/biens/structure/batiments/{bat['id']}/niveaux", headers=agent, json={"numero": 0, "nom": "RDC"}).json()
    n0 = rdc["niveaux"][0]["id"]
    assert client.post(f"/api/biens/structure/batiments/{bat['id']}/niveaux", headers=agent, json={"numero": 0}).status_code == 400
    # plan du niveau (image ou PDF) : gestionnaire seulement, fichier contrôlé
    avec_plan = client.post(f"/api/biens/structure/batiments/{bat['id']}/niveaux/{n0}/plan", headers=agent,
                            files={"fichier": ("rdc.png", PNG, "image/png")})
    assert avec_plan.status_code == 200 and avec_plan.json()["niveaux"][0]["plan_url"].endswith(".png")
    assert client.post(f"/api/biens/structure/batiments/{bat['id']}/niveaux/{n0}/plan", headers=agent,
                       files={"fichier": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 400
    assert client.post(f"/api/biens/structure/batiments/{bat['id']}/niveaux/999999/plan", headers=agent,
                       files={"fichier": ("rdc.png", PNG, "image/png")}).status_code == 404
    lots = client.post(f"/api/biens/structure/batiments/{bat['id']}/lots", headers=agent,
                       json={"reference": "A-01", "niveau_id": n0, "type": "appartement", "surface_m2": "85"}).json()["lots"]
    assert client.post(f"/api/biens/structure/batiments/{bat['id']}/lots", headers=agent, json={"reference": "A-01"}).status_code == 400
    assert client.post(f"/api/biens/structure/batiments/{bat['id']}/lots", headers=inconnu, json={"reference": "Z"}).status_code == 403
    b = _bien(client, agent, org_id, type_bien="appartement", batiment_id=bat["id"], lot_id=lots[0]["id"], parcelle_id=p["id"])
    assert b["lot_id"] == lots[0]["id"] and b["batiment_id"] == bat["id"]
    # liste des bâtiments de l'organisation : membres seulement
    liste = client.get(f"/api/biens/structure/batiments?organisation_id={org_id}", headers=resp).json()
    assert [x["nom"] for x in liste] == ["Résidence Les Palmiers"] and liste[0]["lots"][0]["reference"] == "A-01"
    assert client.get(f"/api/biens/structure/batiments?organisation_id={org_id}", headers=inconnu).status_code == 403
    assert client.get("/api/biens/structure/batiments", headers=inconnu).json() == []


def test_residence_publiee_cree_son_bien(client):
    uid, h = creer_utilisateur(email="p@rezi.ci")
    rid = creer_residence(client, h, titre="Studio Marcory")
    biens = client.get("/api/biens/?mode=location_saisonniere").json()
    assert len(biens) == 1 and biens[0]["residence_id"] == rid and biens[0]["titre"] == "Studio Marcory"
    assert biens[0]["proprietaire_user_id"] == uid and biens[0]["medias"][0]["titre"] == "Façade"
    assert client.delete(f"/api/residences/{rid}", headers=h).json()["archive"] is False
    assert client.get("/api/biens/?mode=location_saisonniere").json() == []


def test_migration_cree_un_bien_par_residence_existante():
    nom = f"rezi_test_{_SUFFIXE}_biens"
    url = creer_base(nom)
    try:
        alembic_upgrade(url, "012_journal_audit")
        eng = sa.create_engine(url)
        with eng.begin() as c:
            c.execute(sa.text("INSERT INTO users (id, email, nom, prenom, hashed_password, role) VALUES (1,'a@x.ci','A','B','h','proprietaire')"))
            c.execute(sa.text("INSERT INTO residences (id, proprietaire_id, titre, type_logement, prix_par_nuit, latitude, longitude, "
                              "photo_facade_url, photos_supplementaires, disponible) VALUES "
                              "(1, 1, 'Villa', 'villa', 50000, 5.3, -4.0, '/f.png', '[\"/a.png\", \"/b.png\"]', true), "
                              "(2, 1, 'Loft', 'loft', 20000, NULL, NULL, NULL, NULL, false)"))
        alembic_upgrade(url)
        with eng.connect() as c:
            biens = c.execute(sa.text("SELECT residence_id, type_bien, statut, prix_nuit, geom IS NOT NULL FROM biens ORDER BY residence_id")).all()
            assert [tuple(b) for b in biens] == [(1, "villa", "disponible", 50000, True), (2, "autre", "indisponible", 20000, False)]
            assert [m for (m,) in c.execute(sa.text("SELECT url FROM medias_bien ORDER BY ordre"))] == ["/f.png", "/a.png", "/b.png"]
            assert c.execute(sa.text("SELECT count(*) FROM residences")).scalar() == 2
        eng.dispose()
    finally:
        supprimer_base(nom)


def test_suppression_d_une_organisation(client):
    from conftest import creer_utilisateur
    _, resp = creer_utilisateur(email="resp@agence.ci")
    _, agent = creer_utilisateur(email="agent2@agence.ci")
    vide = client.post("/api/organisations/", headers=resp, json={"nom": "Agence Test", "type": "agence"}).json()["id"]
    client.post(f"/api/organisations/{vide}/membres", headers=resp, json={"email": "agent2@agence.ci", "role": "agent"})
    # un agent ne supprime pas ; le nom doit être saisi exactement
    assert client.request("DELETE", f"/api/organisations/{vide}", headers=agent, json={"confirmation": "Agence Test"}).status_code == 403
    assert client.request("DELETE", f"/api/organisations/{vide}", headers=resp, json={"confirmation": "agence"}).status_code == 400
    # sans données : effacée, avec ses membres
    r = client.request("DELETE", f"/api/organisations/{vide}", headers=resp, json={"confirmation": "Agence Test"}).json()
    assert r["supprimee"] is True
    assert client.get("/api/organisations/", headers=agent).json() == []
    assert client.get(f"/api/organisations/{vide}", headers=resp).status_code == 404

    # avec un bien : fermée, jamais effacée ; le bien reste
    org = client.post("/api/organisations/", headers=resp, json={"nom": "Agence Pleine", "type": "agence"}).json()["id"]
    bien = client.post("/api/biens/", headers=resp, json={"organisation_id": org, "titre": "Villa", "type_bien": "villa",
                                                          "mode": "vente", "prix_vente": "100000000"}).json()["id"]
    r = client.request("DELETE", f"/api/organisations/{org}", headers=resp, json={"confirmation": "Agence Pleine"}).json()
    assert r["supprimee"] is False and r["fermee"] is True and r["donnees_conservees"] == {"biens": 1}
    assert client.get("/api/organisations/", headers=resp).json() == []
    from database import SessionLocal
    from modules.biens.models import Bien
    db = SessionLocal()
    assert db.query(Bien).filter(Bien.id == bien).count() == 1
    db.close()


def test_visite_360_a_plusieurs_pieces(client):
    from conftest import creer_utilisateur, PNG
    _, h = creer_utilisateur(email="lux@agence.ci")
    _, autre = creer_utilisateur(email="autre@x.ci")
    bien = client.post("/api/biens/", headers=h, json={"titre": "Villa Golf", "type_bien": "villa", "mode": "vente",
                                                       "prix_vente": "500000000"}).json()["id"]
    def visite(piece):
        r = client.post(f"/api/biens/{bien}/medias", headers=h, data={"type": "visite_360", "piece": piece},
                        files={"fichier": ("p.png", PNG, "image/png")})
        assert r.status_code == 200, r.text
        return r.json()["id"]
    salon, cuisine = visite("Salon"), visite("Cuisine")
    photo = client.post(f"/api/biens/{bien}/medias", headers=h, data={"type": "photo"},
                        files={"fichier": ("p.png", PNG, "image/png")}).json()["id"]
    lien = {"vers": cuisine, "yaw": 42.5, "pitch": -5, "texte": "Cuisine"}
    r = client.patch(f"/api/biens/{bien}/medias/{salon}", headers=h, json={"liens": [lien]})
    assert r.status_code == 200 and r.json()["liens"] == [lien] and r.json()["piece"] == "Salon"
    # règles : seulement vers une autre visite 360 du même bien, angles bornés, propriétaire seulement
    assert client.patch(f"/api/biens/{bien}/medias/{salon}", headers=h, json={"liens": [{**lien, "vers": photo}]}).status_code == 400
    assert client.patch(f"/api/biens/{bien}/medias/{salon}", headers=h, json={"liens": [{**lien, "vers": salon}]}).status_code == 400
    assert client.patch(f"/api/biens/{bien}/medias/{salon}", headers=h, json={"liens": [{**lien, "yaw": 400}]}).status_code == 422
    assert client.patch(f"/api/biens/{bien}/medias/{photo}", headers=h, json={"liens": []}).status_code == 400
    assert client.patch(f"/api/biens/{bien}/medias/{salon}", headers=autre, json={"piece": "X"}).status_code in (403, 404)
    # renommer la pièce ne touche pas aux passages
    assert client.patch(f"/api/biens/{bien}/medias/{salon}", headers=h, json={"piece": "Grand salon"}).json()["liens"] == [lien]
    # supprimer la cuisine retire le passage qui y menait
    assert client.delete(f"/api/biens/{bien}/medias/{cuisine}", headers=h).status_code == 200
    medias = client.get(f"/api/biens/{bien}", headers=h).json()["medias"]
    assert [m["liens"] for m in medias if m["id"] == salon] == [[]]
