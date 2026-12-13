from datetime import datetime, timedelta, timezone

import pytest

from conftest import creer_utilisateur


@pytest.fixture
def org(client):
    _, resp = creer_utilisateur(email="resp@agence.ci", prenom="Rita", nom="Diallo")
    aid, agent = creer_utilisateur(email="agent@agence.ci", prenom="Ali", nom="Koné")
    o = client.post("/api/organisations/", headers=resp, json={"nom": "Agence Lagune"}).json()["id"]
    client.post(f"/api/organisations/{o}/membres", headers=resp, json={"email": "agent@agence.ci", "role": "agent"})
    bien = client.post("/api/biens/", headers=agent, json={"titre": "Villa Riviera", "type_bien": "villa", "mode": "vente",
                                                            "prix_vente": "120000000", "organisation_id": o}).json()
    client.post(f"/api/biens/{bien['id']}/statut", headers=agent, json={"statut": "disponible"})
    return o, resp, agent, aid, bien["id"]


def test_parcours_complet_prospect_a_affaire_gagnee(client, org):
    o, resp, agent, aid, bien_id = org
    c = client.post(f"/api/crm/{o}/clients", headers=agent, json={"nom": "Traoré", "prenom": "Awa", "telephone": "0707070707"}).json()
    assert c["types"] == ["prospect"] and c["agent_id"] == aid
    ld = client.post(f"/api/crm/{o}/leads", headers=agent, json={"client_id": c["id"], "bien_id": bien_id, "source": "appel",
                                                                  "besoin": {"budget_max": 130000000, "chambres_min": 4}}).json()
    client.post(f"/api/crm/{o}/interactions", headers=agent, json={"client_id": c["id"], "lead_id": ld["id"], "type": "appel", "contenu": "Premier appel"})
    assert client.get(f"/api/crm/{o}/leads?statut=contacte", headers=agent).json()[0]["id"] == ld["id"]
    client.post(f"/api/crm/{o}/leads/{ld['id']}/statut", headers=agent, json={"statut": "qualifie"})
    opp = client.post(f"/api/crm/{o}/leads/{ld['id']}/convertir", headers=agent,
                      json={"titre": "Achat villa Riviera", "montant_estime": "120000000", "probabilite": 40}).json()
    assert opp["etape"] == "decouverte" and opp["montant_estime"] == 120000000
    debut = datetime(2030, 3, 2, 10, 0, tzinfo=timezone.utc)
    rdv = client.post(f"/api/crm/{o}/rendez-vous", headers=agent, json={"client_id": c["id"], "type": "visite", "bien_id": bien_id,
                                                                        "opportunite_id": opp["id"], "debut": debut.isoformat(), "lieu": "Riviera 3"}).json()
    assert client.get(f"/api/crm/{o}/opportunites", headers=agent).json()[0]["etape"] == "visite"
    # pas deux rendez-vous en même temps pour le même agent
    assert client.post(f"/api/crm/{o}/rendez-vous", headers=agent, json={"client_id": c["id"], "type": "reunion",
                       "debut": (debut + timedelta(minutes=30)).isoformat()}).status_code == 400
    client.post(f"/api/crm/{o}/rendez-vous/{rdv['id']}/compte-rendu", headers=agent,
                json={"statut": "realise", "compte_rendu": "Très intéressée, veut négocier", "interet_client": "fort"})
    for etape in ("offre", "negociation", "accord"):
        assert client.post(f"/api/crm/{o}/opportunites/{opp['id']}/etape", headers=agent, json={"etape": etape}).status_code == 200
    assert client.post(f"/api/crm/{o}/opportunites/{opp['id']}/etape", headers=agent, json={"etape": "gagnee"}).status_code == 400
    g = client.post(f"/api/crm/{o}/opportunites/{opp['id']}/etape", headers=agent,
                    json={"etape": "gagnee", "montant_final": "115000000", "commission": "5750000"}).json()
    assert g["probabilite"] == 100 and g["date_cloture"]
    assert client.post(f"/api/crm/{o}/opportunites/{opp['id']}/etape", headers=agent, json={"etape": "perdue", "motif_perte": "x"}).status_code == 400
    fiche = client.get(f"/api/crm/{o}/clients/{c['id']}/fiche", headers=resp).json()
    assert fiche["client"]["types"] == ["acheteur"] and len(fiche["rendez_vous"]) == 1
    assert {e["type"] for e in fiche["chronologie"]} >= {"interaction.appel", "interaction.visite", "rendez_vous.visite", "opportunite", "lead"}
    tb = client.get(f"/api/crm/{o}/tableau-de-bord", headers=resp).json()
    assert tb["affaires_gagnees"] == 1 and tb["transactions_finalisees"] == 0 and tb["chiffre_affaires_commissions"] == 5750000 and tb["taux_conversion_pct"] == 100.0
    assert tb["visites_realisees"] == 1 and tb["prospects"] == 0
    ali = [a for a in tb["agents"] if a["user_id"] == aid][0]
    assert ali["affaires_gagnees"] == 1 and ali["visites_realisees"] == 1 and ali["commissions"] == 5750000


def test_cloisonnement_entre_organisations(client, org):
    o, resp, agent, aid, bien_id = org
    c = client.post(f"/api/crm/{o}/clients", headers=agent, json={"nom": "Traoré", "email": "awa@x.ci"}).json()
    _, autre = creer_utilisateur(email="autre@agence2.ci")
    o2 = client.post("/api/organisations/", headers=autre, json={"nom": "Agence 2"}).json()["id"]
    assert client.get(f"/api/crm/{o}/clients", headers=autre).status_code == 403
    # même en passant par sa propre organisation, impossible d'atteindre le client d'une autre
    assert client.post(f"/api/crm/{o2}/leads", headers=autre, json={"client_id": c["id"]}).status_code == 404
    assert client.get(f"/api/crm/{o2}/clients/{c['id']}/fiche", headers=autre).status_code == 404
    # un « lecteur » consulte mais n'écrit pas
    creer_utilisateur(email="lecteur@agence.ci")
    client.post(f"/api/organisations/{o}/membres", headers=resp, json={"email": "lecteur@agence.ci", "role": "lecteur"})
    tok = client.post("/api/auth/login", data={"username": "lecteur@agence.ci", "password": "motdepasse"}).json()["access_token"]
    lecteur = {"Authorization": "Bearer " + tok}
    assert client.get(f"/api/crm/{o}/clients", headers=lecteur).status_code == 200
    assert client.post(f"/api/crm/{o}/clients", headers=lecteur, json={"nom": "X", "email": "x@x.ci"}).status_code == 403


def test_validations(client, org):
    o, resp, agent, aid, bien_id = org
    assert client.post(f"/api/crm/{o}/clients", headers=agent, json={"nom": "Sans contact"}).status_code == 422
    assert client.post(f"/api/crm/{o}/clients", headers=agent, json={"nom": "X", "email": "x@x.ci", "types": ["espion"]}).status_code == 422
    c = client.post(f"/api/crm/{o}/clients", headers=agent, json={"nom": "X", "email": "x@x.ci"}).json()
    assert client.post(f"/api/crm/{o}/rendez-vous", headers=agent, json={"client_id": c["id"], "type": "visite",
                       "debut": "2030-01-01T10:00:00Z"}).status_code == 422          # visite sans bien
    _, externe = creer_utilisateur(email="ext@x.ci")
    assert client.post(f"/api/crm/{o}/clients", headers=agent, json={"nom": "Y", "email": "y@x.ci", "agent_id": 999}).status_code == 400
    ld = client.post(f"/api/crm/{o}/leads", headers=agent, json={"client_id": c["id"]}).json()
    assert client.post(f"/api/crm/{o}/leads/{ld['id']}/statut", headers=agent, json={"statut": "perdu"}).status_code == 400
    assert client.post(f"/api/crm/{o}/leads/{ld['id']}/statut", headers=agent, json={"statut": "perdu", "motif_perte": "Budget"}).status_code == 200
    assert client.post(f"/api/crm/{o}/leads/{ld['id']}/convertir", headers=agent, json={"titre": "Affaire"}).status_code == 400


def test_relances(client, org):
    o, resp, agent, aid, bien_id = org
    c = client.post(f"/api/crm/{o}/clients", headers=agent, json={"nom": "X", "email": "x@x.ci"}).json()
    hier = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    demain = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    r1 = client.post(f"/api/crm/{o}/relances", headers=agent, json={"titre": "Rappeler", "echeance": hier, "client_id": c["id"]}).json()
    client.post(f"/api/crm/{o}/relances", headers=agent, json={"titre": "Envoyer plan", "echeance": demain, "client_id": c["id"]})
    assert [r["titre"] for r in client.get(f"/api/crm/{o}/relances?en_retard=true", headers=agent).json()] == ["Rappeler"]
    assert client.get(f"/api/crm/{o}/tableau-de-bord", headers=agent).json()["relances_en_retard"] == 1
    client.post(f"/api/crm/{o}/relances/{r1['id']}/faite", headers=agent)
    assert client.get(f"/api/crm/{o}/relances?en_retard=true", headers=agent).json() == []


def test_demande_publique_de_visite(client, org):
    o, resp, agent, aid, bien_id = org
    corps = {"bien_id": bien_id, "nom": "Kouamé", "telephone": "0101010101", "message": "Visite samedi ?",
             "souhaite_visite": True, "consentement_contact": True}
    assert client.post("/api/crm/contact", json={**corps, "consentement_contact": False}).status_code == 422
    r = client.post("/api/crm/contact", json=corps)
    assert r.status_code == 200 and r.json()["reference_bien"].startswith("RZ-")
    client.post("/api/crm/contact", json={**corps, "message": "Relance"})
    clients = client.get(f"/api/crm/{o}/clients", headers=agent).json()
    assert len(clients) == 1 and clients[0]["source"] == "site"           # même personne : un seul client
    assert len(client.get(f"/api/crm/{o}/leads", headers=agent).json()) == 2
    notifs = client.get("/api/notifications/", headers=agent).json()["notifications"]
    assert notifs[0]["titre"] == "Demande de visite" and "Kouamé" in notifs[0]["texte"]
    # un brouillon ou un bien inconnu n'accepte pas de demande
    assert client.post("/api/crm/contact", json={**corps, "bien_id": 99999}).status_code == 404


def test_evolution_mensuelle_donnees_reelles(client, org):
    o, resp, agent, aid, bien_id = org
    vide = client.get(f"/api/crm/{o}/evolution?mois=6", headers=agent).json()
    assert len(vide["mois"]) == 6 and vide["mois"][-1] == datetime.now(timezone.utc).strftime("%Y-%m")
    assert all(sum(v) == 0 for v in vide["series"].values())           # aucune valeur inventée
    c = client.post(f"/api/crm/{o}/clients", headers=agent, json={"nom": "Kouassi", "telephone": "0101010101"}).json()
    ld = client.post(f"/api/crm/{o}/leads", headers=agent, json={"client_id": c["id"], "bien_id": bien_id}).json()
    opp = client.post(f"/api/crm/{o}/leads/{ld['id']}/convertir", headers=agent, json={"titre": "Achat", "montant_estime": "1000000"}).json()
    client.post(f"/api/crm/{o}/opportunites/{opp['id']}/etape", headers=agent,
                json={"etape": "gagnee", "montant_final": "1000000", "commission": "50000"})
    e = client.get(f"/api/crm/{o}/evolution", headers=agent).json()
    assert len(e["mois"]) == 12
    assert e["series"]["demandes"][-1] == 1
    assert e["series"]["affaires"][-1] == 1 and e["series"]["commissions"][-1] == 50000
    # cloisonnement : une autre organisation ne lit pas ces chiffres
    _, autre = creer_utilisateur(email="intrus@ailleurs.ci")
    assert client.get(f"/api/crm/{o}/evolution", headers=autre).status_code in (403, 404)
