"""Un formulaire envoyé deux fois (double clic, Entrée + clic, réseau lent) ne crée qu'un objet."""
import threading
from datetime import date

from conftest import creer_utilisateur

BIEN = {"titre": "Villa Riviera Golf", "type_bien": "villa", "mode": "location", "loyer_mensuel": "500000"}


def test_bien_cree_une_seule_fois_avec_la_meme_cle(client):
    _, h = creer_utilisateur(email="chef@agence.ci")
    cle = {**h, "Idempotency-Key": "formulaire-bien-0001"}
    a = client.post("/api/biens/", headers=cle, json=BIEN).json()
    b = client.post("/api/biens/", headers=cle, json=BIEN).json()
    assert a["id"] == b["id"] and a["reference"] == b["reference"]
    assert len(client.get("/api/biens/?mes_biens=true", headers=h).json()) == 1
    # un autre formulaire (autre clé) crée bien un second bien ; sans clé : comportement inchangé
    client.post("/api/biens/", headers={**h, "Idempotency-Key": "formulaire-bien-0002"}, json=BIEN)
    client.post("/api/biens/", headers=h, json=BIEN)
    assert len(client.get("/api/biens/?mes_biens=true", headers=h).json()) == 3
    # la clé d'un autre utilisateur ne lui donne pas accès au bien
    _, autre = creer_utilisateur(email="autre@x.ci")
    c = client.post("/api/biens/", headers={**autre, "Idempotency-Key": "formulaire-bien-0001"}, json=BIEN).json()
    assert c["id"] != a["id"]


def test_deux_envois_simultanes_ne_creent_qu_un_bien(client):
    _, h = creer_utilisateur(email="chef@agence.ci")
    cle = {**h, "Idempotency-Key": "formulaire-simultane-01"}
    ids, depart = [], threading.Barrier(2)

    def envoyer():
        depart.wait()
        ids.append(client.post("/api/biens/", headers=cle, json=BIEN).json()["id"])
    fils = [threading.Thread(target=envoyer) for _ in range(2)]
    [f.start() for f in fils]
    [f.join(30) for f in fils]
    assert len(ids) == 2 and ids[0] == ids[1]
    assert len(client.get("/api/biens/?mes_biens=true", headers=h).json()) == 1


def test_organisation_client_bail_et_paiement_une_seule_fois(client):
    _, h = creer_utilisateur(email="chef@agence.ci")
    k = lambda n: {**h, "Idempotency-Key": f"cle-{n}-000000"}
    o1 = client.post("/api/organisations/", headers=k("org"), json={"nom": "Agence", "type": "agence"}).json()
    o2 = client.post("/api/organisations/", headers=k("org"), json={"nom": "Agence", "type": "agence"}).json()
    assert o1["id"] == o2["id"] and len(client.get("/api/organisations/", headers=h).json()) == 1
    org = o1["id"]
    c1 = client.post(f"/api/crm/{org}/clients", headers=k("cli"), json={"nom": "Traoré", "telephone": "0102"}).json()
    c2 = client.post(f"/api/crm/{org}/clients", headers=k("cli"), json={"nom": "Traoré", "telephone": "0102"}).json()
    assert c1["id"] == c2["id"] and len(client.get(f"/api/crm/{org}/clients", headers=h).json()) == 1
    bien = client.post("/api/biens/", headers=h, json={**BIEN, "organisation_id": org}).json()["id"]
    corps = {"bien_id": bien, "organisation_id": org, "bailleur_nom": "SCI Lagune", "locataire_nom": "Aya Kouassi",
             "loyer_mensuel": "500000", "date_debut": date.today().replace(day=1).isoformat()}
    b1 = client.post("/api/location/baux", headers=k("bail"), json=corps).json()
    b2 = client.post("/api/location/baux", headers=k("bail"), json=corps).json()
    assert b1["id"] == b2["id"] and len(client.get("/api/location/baux", headers=h).json()) == 1
    paiement = {"montant": "200000", "date_paiement": date.today().isoformat(), "mode": "especes"}
    r1 = client.post(f"/api/location/baux/{b1['id']}/encaissements", headers=k("pay"), json=paiement).json()
    r2 = client.post(f"/api/location/baux/{b1['id']}/encaissements", headers=k("pay"), json=paiement).json()
    assert r2["deja_enregistre"] is True
    assert r1["bail"]["soldes"]["total_paye"] == 200000 and r2["bail"]["soldes"]["total_paye"] == 200000
