"""Séjours au niveau des plateformes de réservation : prix, calendrier, instantané, annulation, iCal."""
from datetime import date, datetime, timedelta

import pytest

from conftest import creer_utilisateur, creer_residence
from test_metier import _sejour_termine


def _j(n):
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture
def hote(client):
    uid, h = creer_utilisateur(email="hote@rezi.ci", role="proprietaire")
    rid = creer_residence(client, h, prix=10000)
    return uid, h, rid


def _regler(client, h, rid, **champs):
    r = client.put(f"/api/residences/{rid}", headers=h, data={k: str(v) for k, v in champs.items()})
    assert r.status_code == 200, r.text
    return r.json()


def test_devis_reductions_menage_minimum_et_prix_serveur(client, hote):
    _, h, rid = hote
    _regler(client, h, rid, frais_menage=5000, sejour_min_nuits=2, reduction_semaine_pct=10, reduction_mois_pct=25)
    assert client.get(f"/api/residences/{rid}/devis?date_debut={_j(10)}&date_fin={_j(11)}").status_code == 400   # 1 nuit < 2
    d = client.get(f"/api/residences/{rid}/devis?date_debut={_j(10)}&date_fin={_j(13)}").json()
    assert (d["nuits"], d["sous_total"], d["reduction"], d["frais_menage"], d["total"]) == (3, 30000, 0, 5000, 35000)
    d = client.get(f"/api/residences/{rid}/devis?date_debut={_j(10)}&date_fin={_j(17)}").json()
    assert d["reduction_pct"] == 10 and d["total"] == 70000 - 7000 + 5000
    d = client.get(f"/api/residences/{rid}/devis?date_debut={_j(10)}&date_fin={_j(40)}").json()
    assert d["reduction_pct"] == 25 and d["total"] == 300000 - 75000 + 5000
    _, v = creer_utilisateur(email="v@rezi.ci")
    resa = client.post("/api/reservations/", headers=v, json={"residence_id": rid, "date_debut": _j(10), "date_fin": _j(17), "nb_personnes": 1}).json()
    assert float(resa["prix_total"]) == 68000 and resa["detail_prix"]["reduction"] == 7000 and resa["statut"] == "en_attente"


def test_dates_bloquees_recherche_et_reservation_instantanee(client, hote):
    _, h, rid = hote
    autre = creer_residence(client, h, titre="Villa Bassam", prix=50000)
    b = client.post(f"/api/residences/{rid}/indisponibilites", headers=h, json={"date_debut": _j(20), "date_fin": _j(25), "motif": "Travaux"}).json()
    assert {"debut": _j(20), "fin": _j(25)} in client.get(f"/api/residences/{rid}/dates-reservees").json()
    ids = [r["id"] for r in client.get(f"/api/residences/?date_debut={_j(22)}&date_fin={_j(24)}").json()]
    assert rid not in ids and autre in ids
    assert rid in [r["id"] for r in client.get(f"/api/residences/?date_debut={_j(30)}&date_fin={_j(32)}").json()]
    _, v = creer_utilisateur(email="v@rezi.ci")
    assert client.post("/api/reservations/", headers=v, json={"residence_id": rid, "date_debut": _j(24), "date_fin": _j(26)}).status_code == 400
    # voyageurs et tri
    assert client.get("/api/residences/?voyageurs=50").json() == []
    prix = [r["prix_par_nuit"] for r in client.get("/api/residences/?tri=prix_desc").json()]
    assert prix == sorted(prix, reverse=True)
    # réservation instantanée : confirmée tout de suite, et le logement disparaît de la recherche
    _regler(client, h, rid, reservation_instantanee="true")
    r = client.post("/api/reservations/", headers=v, json={"residence_id": rid, "date_debut": _j(30), "date_fin": _j(32)}).json()
    assert r["statut"] == "confirmee"
    assert rid not in [x["id"] for x in client.get(f"/api/residences/?date_debut={_j(31)}&date_fin={_j(33)}").json()]
    # débloquer
    assert client.delete(f"/api/residences/{rid}/indisponibilites/{b['id']}", headers=v).status_code == 403
    assert client.delete(f"/api/residences/{rid}/indisponibilites/{b['id']}", headers=h).status_code == 200
    assert client.post("/api/reservations/", headers=v, json={"residence_id": rid, "date_debut": _j(24), "date_fin": _j(26)}).status_code == 200


def test_annulation_selon_les_conditions(client, hote):
    _, h, rid = hote
    _regler(client, h, rid, reservation_instantanee="true", politique_annulation="moderee")
    _, v = creer_utilisateur(email="v@rezi.ci")
    proche = client.post("/api/reservations/", headers=v, json={"residence_id": rid, "date_debut": _j(2), "date_fin": _j(4)}).json()
    loin = client.post("/api/reservations/", headers=v, json={"residence_id": rid, "date_debut": _j(30), "date_fin": _j(32)}).json()
    a = client.get(f"/api/reservations/{proche['id']}/annulation", headers=v).json()
    assert a["politique"] == "moderee" and a["montant_remboursable"] == 10000      # moins de 5 jours : 50 %
    assert client.get(f"/api/reservations/{loin['id']}/annulation", headers=v).json()["montant_remboursable"] == 20000
    annulee = client.post(f"/api/reservations/{proche['id']}/annuler", headers=v).json()
    assert annulee["statut"] == "annulee" and annulee["montant_remboursable"] == 10000
    # annulation par l'hôte : tout est remboursé
    assert client.post(f"/api/reservations/{loin['id']}/annuler", headers=h).json()["montant_remboursable"] == 20000
    assert client.put(f"/api/residences/{rid}", headers=h, data={"politique_annulation": "gratuite"}).status_code == 400


def test_l_hote_repond_a_un_avis(client, hote):
    _, h, rid = hote
    uid, v = creer_utilisateur(email="v@rezi.ci")
    _sejour_termine(rid, uid)
    client.post(f"/api/residences/{rid}/avis", headers=v, json={"note": 4, "texte": "Bien"})
    aid = client.get(f"/api/residences/{rid}/avis").json()[0]["id"]
    assert client.post(f"/api/reservations/avis/{aid}/reponse", headers=v, json={"texte": "Moi-même"}).status_code == 403
    assert client.post(f"/api/reservations/avis/{aid}/reponse", headers=h, json={"texte": "Merci, à bientôt !"}).status_code == 200
    assert client.get(f"/api/residences/{rid}/avis").json()[0]["reponse"]["texte"] == "Merci, à bientôt !"


def test_ical_export_secret_et_import_controle(client, hote, monkeypatch):
    from services import sejours
    _, h, rid = hote
    _, intrus = creer_utilisateur(email="i@rezi.ci")
    client.post(f"/api/residences/{rid}/indisponibilites", headers=h, json={"date_debut": _j(5), "date_fin": _j(7)})
    assert client.get(f"/api/residences/{rid}/calendrier", headers=intrus).status_code == 403
    lien = client.get(f"/api/residences/{rid}/calendrier", headers=h).json()["ical_export"]
    ics = client.get(lien)
    assert ics.status_code == 200 and "BEGIN:VEVENT" in ics.text and f"DTSTART;VALUE=DATE:{_j(5).replace('-', '')}" in ics.text
    assert client.get(f"/api/residences/{rid}/calendrier.ics?jeton=faux").status_code == 404
    # import : jamais vers une adresse interne ni en http
    for url in ("http://exemple.ci/cal.ics", "https://127.0.0.1/cal.ics", "https://localhost/cal.ics"):
        assert client.put(f"/api/residences/{rid}/ical-import", headers=h, json={"url": url}).status_code == 400
    texte = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:abc@airbnb\r\nDTSTART;VALUE=DATE:" + _j(40).replace("-", "")
             + "\r\nDTEND;VALUE=DATE:" + _j(43).replace("-", "") + "\r\nSUMMARY:Airbnb (Not available)\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")

    class Rep:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n): return texte.encode()

    class Ouvreur:
        def open(self, req, timeout=None): return Rep()
    monkeypatch.setattr(sejours, "verifier_url_ical", lambda u: u)
    monkeypatch.setattr(sejours.urllib.request, "build_opener", lambda *a: Ouvreur())
    r = client.put(f"/api/residences/{rid}/ical-import", headers=h, json={"url": "https://www.airbnb.com/calendar/ical/1.ics"})
    assert r.status_code == 200 and r.json()["importees"] == 1
    assert {"debut": _j(40), "fin": _j(43)} in client.get(f"/api/residences/{rid}/dates-reservees").json()
    assert "Airbnb" not in client.get(f"/api/residences/{rid}/calendrier.ics?jeton={sejours.jeton_ical(rid)}").text  # pas renvoyé
    assert client.put(f"/api/residences/{rid}/ical-import", headers=h, json={"url": None}).json()["importees"] == 0
