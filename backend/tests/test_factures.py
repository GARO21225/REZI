import pytest

from conftest import creer_utilisateur


@pytest.fixture
def agence(client):
    _, resp = creer_utilisateur(email="resp@agence.ci", prenom="Rita")
    _, agent = creer_utilisateur(email="agent@agence.ci")
    _, autre = creer_utilisateur(email="autre@x.ci")
    org = client.post("/api/organisations/", headers=resp, json={"nom": "Agence Lagune", "type": "agence"}).json()["id"]
    client.post(f"/api/organisations/{org}/membres", headers=resp, json={"email": "agent@agence.ci", "role": "agent"})
    return org, resp, agent, autre


def _brouillon(client, h, org, **kw):
    corps = {"organisation_id": org, "client_nom": "M. Koné", "objet": "Honoraires de vente — Villa Cocody",
             "lignes": [{"libelle": "Commission 5 % sur 100 000 000", "quantite": 1, "prix_unitaire": 5000000},
                        {"libelle": "Frais de dossier", "quantite": 2, "prix_unitaire": 25001}], **kw}
    r = client.post("/api/factures/", headers=h, json=corps)
    assert r.status_code == 200, r.text
    return r.json()


def test_facture_brouillon_emission_paiement(client, agence):
    org, resp, agent, autre = agence
    f = _brouillon(client, agent, org)
    # 5 000 000 + 2 × 25 001 = 5 050 002 HT ; TVA 18 % = 909 000,36 → 909 000 (FCFA sans décimale)
    assert (f["montant_ht"], f["montant_tva"], f["montant_ttc"], f["numero"], f["statut"]) == (5050002, 909000, 5959002, None, "brouillon")
    assert "BROUILLON" in client.get(f"/api/factures/{f['id']}/document", headers=agent).text
    m = client.put(f"/api/factures/{f['id']}", headers=agent, json={"organisation_id": org, "client_nom": "M. Koné", "objet": "Honoraires",
                   "lignes": [{"libelle": "Commission", "quantite": 1, "prix_unitaire": 1000000}], "tva_pct": 0}).json()
    assert m["montant_ttc"] == 1000000 and m["montant_tva"] == 0
    e = client.post(f"/api/factures/{f['id']}/emettre", headers=agent).json()
    assert e["statut"] == "emise" and e["numero"].startswith("FA-") and e["date_emission"]
    assert client.put(f"/api/factures/{f['id']}", headers=agent, json={"organisation_id": org, "client_nom": "Client modifié", "objet": "Modif",
                      "lignes": [{"libelle": "Rien", "quantite": 1, "prix_unitaire": 1}]}).status_code == 400   # plus modifiable
    assert client.post(f"/api/factures/{f['id']}/emettre", headers=agent).status_code == 400
    f2 = client.post(f"/api/factures/{_brouillon(client, agent, org)['id']}/emettre", headers=agent).json()
    assert f2["numero"] != e["numero"]                                                     # jamais deux fois le même numéro
    l = client.get(f"/api/factures/?organisation_id={org}", headers=resp).json()
    assert l["a_encaisser"] == 1000000 + f2["montant_ttc"] and len(l["factures"]) == 2
    assert client.post(f"/api/factures/{f['id']}/payee", headers=agent, json={"payee_le": "2099-01-01", "mode": "virement"}).status_code == 400
    p = client.post(f"/api/factures/{f['id']}/payee", headers=agent, json={"payee_le": e["date_emission"], "mode": "mobile_money"}).json()
    assert p["statut"] == "payee" and "Réglée le" in client.get(f"/api/factures/{f['id']}/document", headers=agent).text
    assert client.get(f"/api/factures/?organisation_id={org}", headers=resp).json()["encaisse_annee"] == 1000000


def test_annulation_et_droits(client, agence):
    org, resp, agent, autre = agence
    f = client.post(f"/api/factures/{_brouillon(client, agent, org)['id']}/emettre", headers=agent).json()
    assert client.get(f"/api/factures/?organisation_id={org}", headers=autre).status_code == 403
    assert client.get(f"/api/factures/{f['id']}/document", headers=autre).status_code == 403
    assert client.post(f"/api/factures/{f['id']}/annuler", headers=agent, json={"motif": "Erreur de montant"}).status_code == 403  # agent : non
    a = client.post(f"/api/factures/{f['id']}/annuler", headers=resp, json={"motif": "Erreur de montant"}).json()
    assert a["statut"] == "annulee" and a["numero"] == f["numero"]                         # rien n'est effacé
    assert "ANNULÉE" in client.get(f"/api/factures/{f['id']}/document", headers=resp).text
    assert client.post("/api/factures/", headers=agent, json={"organisation_id": org, "client_nom": "X", "objet": "Vide", "lignes": []}).status_code == 422
    assert client.post("/api/factures/", headers=autre, json={"organisation_id": org, "client_nom": "Intrus SA", "objet": "Intrus",
                       "lignes": [{"libelle": "Ligne", "quantite": 1, "prix_unitaire": 1}]}).status_code == 403
