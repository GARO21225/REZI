"""Règles métier : réservations, avis, favoris, archivage, demandes propriétaire."""
import threading
from datetime import datetime, timedelta

import pytest

from conftest import creer_utilisateur, creer_residence


@pytest.fixture
def proprio_et_residence(client):
    uid, h = creer_utilisateur(email="p@rezi.ci", role="proprietaire")
    return uid, h, creer_residence(client, h, prix=10000)


def _reserver(client, h, rid, debut="2030-01-10", fin="2030-01-12", **kw):
    return client.post("/api/reservations/", headers=h, json=dict(residence_id=rid, date_debut=debut, date_fin=fin, **kw))


def _sejour_termine(rid, uid):
    """Séjour passé et terminé, inséré directement (l'API refuse les dates passées)."""
    from database import SessionLocal
    from models.reservation import Reservation
    db = SessionLocal()
    r = Reservation(usager_id=uid, residence_id=rid, date_debut=datetime.now() - timedelta(days=5),
                    date_fin=datetime.now() - timedelta(days=3), nb_personnes=1, prix_total=20000, statut="terminee")
    db.add(r)
    db.commit()
    rid_ = r.id
    db.close()
    return rid_


@pytest.mark.parametrize("corps,attendu", [
    (dict(debut="2020-01-01", fin="2020-01-03"), 422),          # passé
    (dict(debut="2030-01-12", fin="2030-01-10"), 422),          # fin avant début
    (dict(nb_personnes=0), 422),
    (dict(nb_personnes=-5), 422),
    (dict(nb_personnes=50), 400),                               # au-delà de la capacité (2)
    (dict(debut="2030-01-01", fin="2031-06-01"), 422),          # plus de 365 nuits
])
def test_reservation_validee(client, proprio_et_residence, corps, attendu):
    _, _, rid = proprio_et_residence
    _, h = creer_utilisateur(email="l@rezi.ci")
    assert _reserver(client, h, rid, **corps).status_code == attendu


def test_pas_de_reservation_de_sa_propre_residence(client, proprio_et_residence):
    _, h, rid = proprio_et_residence
    assert _reserver(client, h, rid).status_code == 400


def test_double_reservation_concurrente(client, proprio_et_residence):
    _, _, rid = proprio_et_residence
    entetes = [creer_utilisateur(email=f"l{i}@rezi.ci")[1] for i in range(6)]
    statuts = []
    depart = threading.Barrier(len(entetes))

    def reserver(h):
        depart.wait()
        statuts.append(_reserver(client, h, rid).status_code)

    fils = [threading.Thread(target=reserver, args=(h,)) for h in entetes]
    [f.start() for f in fils]
    [f.join() for f in fils]
    assert sorted(statuts) == [200] + [400] * 5


def test_transitions_de_statut(client, proprio_et_residence):
    _, hp, rid = proprio_et_residence
    _, hl = creer_utilisateur(email="l@rezi.ci")
    resa = _reserver(client, hl, rid).json()["id"]
    put = lambda h, st: client.put(f"/api/reservations/{resa}/statut?statut={st}", headers=h).status_code
    assert put(hl, "confirmee") == 400           # le locataire ne confirme pas lui-même
    assert put(hp, "terminee") == 400            # pas terminée avant la fin du séjour
    assert put(hp, "confirmee") == 200
    assert put(hp, "refusee") == 400             # confirmée → refusée interdit
    _, autre = creer_utilisateur(email="x@rezi.ci")
    assert client.post(f"/api/reservations/{resa}/annuler", headers=autre).status_code == 403
    assert client.post(f"/api/reservations/{resa}/annuler", headers=hl).status_code == 200
    # les dates sont de nouveau libres
    assert _reserver(client, autre, rid).status_code == 200


def test_avis_exige_un_sejour_termine_et_un_seul(client, proprio_et_residence):
    _, _, rid = proprio_et_residence
    uid, h = creer_utilisateur(email="v@rezi.ci", prenom="Yao", nom="Kouassi")
    avis = {"note": 4, "texte": "Très bien"}
    assert client.post(f"/api/residences/{rid}/avis", headers=h, json=avis).status_code == 400
    _sejour_termine(rid, uid)
    assert client.post(f"/api/residences/{rid}/avis", headers=h, json=avis).status_code == 200
    assert client.post(f"/api/residences/{rid}/avis", headers=h, json=avis).status_code == 400
    assert client.post(f"/api/residences/{rid}/avis", headers=h, json={"note": 9, "texte": "x"}).status_code == 422
    liste = client.get(f"/api/residences/{rid}/avis").json()
    assert liste[0]["auteur"] == "Yao K." and liste[0]["verifie"] is True
    assert client.get(f"/api/reservations/residences/{rid}/avis").json() == liste   # ancien chemin
    r = client.get(f"/api/residences/{rid}").json()
    assert r["nb_avis"] == 1 and r["note_moyenne"] == 4.0


def test_favoris_sous_les_deux_chemins(client, proprio_et_residence):
    _, _, rid = proprio_et_residence
    _, h = creer_utilisateur(email="f@rezi.ci")
    assert client.post(f"/api/favoris/{rid}", headers=h).status_code == 200
    assert client.post("/api/favoris/999999", headers=h).status_code == 404
    favs = client.get("/api/favoris", headers=h).json()
    assert favs[0]["residence_id"] == rid and favs[0]["titre"] == "Studio Cocody" and favs[0]["prix"] == 10000
    assert client.get("/api/users/favoris", headers=h).json()[0]["residence_id"] == rid
    assert client.delete(f"/api/favoris/{rid}", headers=h).status_code == 200
    assert client.get("/api/favoris", headers=h).json() == []


def test_suppression_archive_si_historique(client, proprio_et_residence):
    _, hp, rid = proprio_et_residence
    _, hl = creer_utilisateur(email="l@rezi.ci")
    _reserver(client, hl, rid)
    r = client.delete(f"/api/residences/{rid}", headers=hp)
    assert r.status_code == 200 and r.json()["archive"] is True
    assert rid not in [x["id"] for x in client.get("/api/residences/").json()]
    assert client.get("/api/reservations/mes-reservations", headers=hl).json()[0]["residence_titre"] == "Studio Cocody"
    # sans historique : vraie suppression
    rid2 = creer_residence(client, hp, titre="Vide")
    assert client.delete(f"/api/residences/{rid2}", headers=hp).json()["archive"] is False


def test_recherche_par_rayon_et_champs_flutter(client):
    _, h = creer_utilisateur(email="p@rezi.ci")
    creer_residence(client, h, titre="Cocody")          # 5.35, -3.98
    r = client.get("/api/residences/?lat=5.35&lng=-3.98&rayon_km=5").json()
    assert len(r) == 1 and r[0]["distance_km"] == 0.0 and r[0]["type"] == "studio" and r[0]["photos"]
    assert client.get("/api/residences/?lat=7.69&lng=-5.03&rayon_km=5").json() == []   # Bouaké
    assert len(client.get("/api/residences/?type=studio").json()) == 1
    assert client.get("/api/residences/?type=villa").json() == []


def test_demande_proprietaire(client):
    uid, h = creer_utilisateur(email="u@rezi.ci")
    _, admin = creer_utilisateur(email="admin@rezi.ci", role="admin")
    r = client.post("/api/users/demande-proprietaire", headers=h, json={"ville": "Abidjan", "type_bien": "villa", "pirate": "x"})
    assert r.status_code == 200 and r.json()["statut"] == "en_attente" and "pirate" not in r.json()["donnees"]
    assert client.post("/api/users/demande-proprietaire", headers=h).json()["message"].startswith("Demande déjà")
    assert client.get("/api/users/demandes-proprietaire", headers=h).status_code == 403
    demandes = client.get("/api/users/demandes-proprietaire", headers=admin).json()
    assert len(demandes) == 1 and demandes[0]["utilisateur"]["email"] == "u@rezi.ci"
    assert client.post(f"/api/users/demandes-proprietaire/{demandes[0]['id']}/valider", headers=admin).status_code == 200
    assert client.get("/api/auth/me", headers=h).json()["role"] == "proprietaire"


def test_contrat_champs_lus_par_flutter(client, proprio_et_residence):
    """Pendant de flutter_app/test/contrat_api_test.dart : mêmes noms de champs."""
    puid, hp, rid = proprio_et_residence
    r = client.get(f"/api/residences/{rid}").json()
    assert {"type", "prix", "photos", "note", "titre", "latitude", "longitude", "disponible"} <= r.keys()
    uid, h = creer_utilisateur(email="l@rezi.ci")
    resa = _reserver(client, h, rid).json()
    assert {"id", "residence_id", "date_debut", "date_fin", "montant", "statut", "residence_titre"} <= resa.keys()
    _sejour_termine(rid, uid)
    client.post(f"/api/residences/{rid}/avis", headers=h, json={"note": 4, "texte": "Bien"})
    avis = client.get(f"/api/residences/{rid}/avis").json()[0]
    assert {"id", "auteur", "note", "commentaire", "date"} <= avis.keys()
    conv = client.post(f"/api/messages/conversations?other_user_id={puid}", headers=h).json()
    c = client.get("/api/messages/conversations", headers=h).json()[0]
    assert {"id", "other_user", "dernier_message", "derniere_activite", "non_lus"} <= c.keys()
    assert {"prenom", "nom"} <= c["other_user"].keys()
    jeton = h["Authorization"].split()[1]
    with client.websocket_connect(f"/api/messages/ws/{uid}?token={jeton}") as ws:
        ws.send_json({"type": "message", "conversation_id": conv["id"], "contenu": "Salut"})
        m = ws.receive_json()
        while m.get("type") != "message":
            m = ws.receive_json()
    assert {"type", "id", "conversation_id", "sender_id", "contenu", "created_at"} <= m.keys()
    hist = client.get(f"/api/messages/conversations/{conv['id']}/messages", headers=h).json()
    assert {"id", "sender_id", "contenu", "created_at", "lu"} <= hist[0].keys()


def test_liste_des_comptes_reservee_aux_admins(client):
    _, h = creer_utilisateur(email="u@rezi.ci")
    _, admin = creer_utilisateur(email="admin@rezi.ci", role="admin")
    assert client.get("/api/users/", headers=h).status_code == 403
    comptes = client.get("/api/users/?recherche=u@", headers=admin).json()
    assert [c["email"] for c in comptes] == ["u@rezi.ci"] and "hashed_password" not in comptes[0]


def test_postgis_rayon_tri_et_geojson(client):
    _, h = creer_utilisateur(email="p@rezi.ci")

    def publier(titre, lat, lng):
        r = client.post("/api/residences/", headers=h, data=dict(titre=titre, adresse="a", latitude=str(lat), longitude=str(lng),
                        type_logement="studio", prix_par_nuit="1000"),
                        files={"photo_facade": ("x.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 10, "image/png")})
        assert r.status_code == 200, r.text
        return r.json()["id"]
    plateau = publier("Plateau", 5.3197, -4.0167)
    cocody = publier("Cocody", 5.3600, -3.9800)
    publier("Bouaké", 7.6900, -5.0300)
    # depuis le Plateau : Plateau (0 km) puis Cocody (~6 km) ; Bouaké (~300 km) exclue
    r = client.get("/api/residences/?lat=5.3197&lng=-4.0167&rayon_km=10").json()
    assert [x["id"] for x in r] == [plateau, cocody] and 5 < r[1]["distance_km"] < 7
    assert [x["titre"] for x in client.get("/api/residences/?lat=5.3197&lng=-4.0167&rayon_km=1").json()] == ["Plateau"]
    # la position suit une modification des coordonnées (déclencheur)
    from database import SessionLocal
    from models.residence import Residence
    db = SessionLocal()
    db.query(Residence).filter(Residence.id == cocody).update({"latitude": 7.69, "longitude": -5.03})
    db.commit()
    db.close()
    assert [x["titre"] for x in client.get("/api/residences/?lat=5.3197&lng=-4.0167&rayon_km=10").json()] == ["Plateau"]
    geo = client.get("/api/residences/geojson?bbox=-4.1,5.2,-3.9,5.5").json()
    assert geo["type"] == "FeatureCollection" and [f["properties"]["titre"] for f in geo["features"]] == ["Plateau"]
    assert geo["features"][0]["geometry"] == {"type": "Point", "coordinates": [-4.0167, 5.3197]}
    assert client.get("/api/residences/geojson?bbox=abc").status_code == 400
