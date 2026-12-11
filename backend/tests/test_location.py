from datetime import date, datetime, timedelta, timezone

import pytest

from conftest import creer_utilisateur


def _mois(d: date, n: int) -> date:
    """Premier jour du mois situé n mois avant/après d."""
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


@pytest.fixture
def location(client):
    """Une agence sous mandat de gestion, le propriétaire, un locataire avec compte, un bien à louer."""
    pid, proprio = creer_utilisateur(email="proprio@x.ci", prenom="Koffi", nom="Yao")
    _, agent = creer_utilisateur(email="agent@agence.ci")
    lid, locataire = creer_utilisateur(email="locataire@x.ci", prenom="Aya", nom="Kouassi")
    _, autre = creer_utilisateur(email="curieux@x.ci")
    org = client.post("/api/organisations/", headers=agent, json={"nom": "Agence Plateau", "type": "agence"}).json()["id"]
    bien = client.post("/api/biens/", headers=agent, json={
        "organisation_id": org, "titre": "Appartement 3 pièces", "type_bien": "appartement", "mode": "location",
        "loyer_mensuel": "250000", "adresse": "Rue des Jardins", "ville": "Abidjan", "commune": "Cocody"})
    assert bien.status_code == 200, bien.text
    return dict(org=org, bien=bien.json()["id"], proprio=proprio, pid=pid, agent=agent, locataire=locataire, lid=lid, autre=autre)


def test_bail_echeancier_encaissements_quittance(client, location):
    L = location
    debut = _mois(date.today(), -2).replace(day=16)        # entrée le 16 il y a deux mois : 1er mois au prorata
    r = client.post("/api/location/baux", headers=L["agent"], json={
        "bien_id": L["bien"], "organisation_id": L["org"], "bailleur_user_id": L["pid"],
        "locataire_nom": "Aya Kouassi", "locataire_email": "locataire@x.ci", "locataire_telephone": "0700000000",
        "loyer_mensuel": "250000", "charges_mensuelles": "15000", "depot_garantie": "500000",
        "date_debut": debut.isoformat(), "jour_echeance": 5})
    assert r.status_code == 200, r.text
    bail = r.json()
    assert bail["reference"].startswith("BL-") and bail["bailleur_nom"] == "Koffi Yao" and bail["locataire_user_id"] == L["lid"]
    assert bail["loyer_mensuel"] == 250000           # nombre JSON exact, pas une chaîne
    assert client.get(f"/api/biens/{L['bien']}", headers=L["agent"]).json()["statut"] == "loue"
    ech = bail["echeances"]
    assert [e["periode"] for e in ech] == [_mois(date.today(), k).isoformat() for k in (-2, -1, 0)]   # jamais de mois futur
    import calendar
    jours = calendar.monthrange(debut.year, debut.month)[1]
    nb = jours - 15
    assert ech[0]["loyer"] == round(250000 * nb / jours) and ech[0]["charges"] == round(15000 * nb / jours)
    assert ech[0]["debut"] == debut.isoformat()
    assert ech[1]["montant_du"] == 265000 and ech[1]["statut"] == "en_retard"
    assert bail["soldes"]["echeances_en_retard"] >= 2

    # le même bien ne peut pas avoir deux baux en cours
    assert client.post("/api/location/baux", headers=L["agent"], json={
        "bien_id": L["bien"], "organisation_id": L["org"], "locataire_nom": "Yao Ama", "loyer_mensuel": "1",
        "date_debut": date.today().isoformat()}).status_code == 400

    # droits : le locataire lit mais n'encaisse pas ; un tiers ne voit rien
    assert client.get(f"/api/location/baux/{bail['id']}", headers=L["locataire"]).status_code == 200
    assert client.get(f"/api/location/baux/{bail['id']}", headers=L["autre"]).status_code == 404
    paiement = {"montant": "100000", "date_paiement": date.today().isoformat(), "mode": "mobile_money", "reference": "MP-1"}
    assert client.post(f"/api/location/baux/{bail['id']}/encaissements", headers=L["locataire"], json=paiement).status_code == 403
    assert client.post(f"/api/location/baux/{bail['id']}/encaissements", headers=L["autre"], json=paiement).status_code == 404
    # pas de trop-perçu, pas de paiement daté dans le futur
    total = sum(e["montant_du"] for e in ech)
    assert client.post(f"/api/location/baux/{bail['id']}/encaissements", headers=L["agent"],
                       json={**paiement, "montant": str(total + 1)}).status_code == 400
    assert client.post(f"/api/location/baux/{bail['id']}/encaissements", headers=L["agent"],
                       json={**paiement, "date_paiement": (date.today() + timedelta(days=1)).isoformat()}).status_code == 422

    # un paiement couvrant le 1er mois + une partie du 2e : imputé du plus ancien au plus récent
    montant = ech[0]["montant_du"] + 100000
    r = client.post(f"/api/location/baux/{bail['id']}/encaissements", headers=L["agent"],
                    json={**paiement, "montant": str(montant)}).json()
    assert [i["montant"] for i in r["imputations"]] == [ech[0]["montant_du"], 100000]
    assert len(r["quittances"]) == 1 and r["quittances"][0].startswith("QT-")
    e1, e2 = r["bail"]["echeances"][:2]
    assert e1["statut"] == "payee" and e1["quittance_numero"] == r["quittances"][0]
    assert e2["montant_paye"] == 100000 and e2["reste"] == 165000 and e2["quittance_numero"] is None
    notifs = client.get("/api/notifications/", headers=L["locataire"]).json()["notifications"]
    assert notifs[0]["titre"] == "Paiement de loyer enregistré" and r["quittances"][0] in notifs[0]["texte"]

    # quittance : seulement pour une échéance soldée, lisible par le locataire, données échappées
    q = client.get(f"/api/location/echeances/{e1['id']}/quittance", headers=L["locataire"])
    assert q.status_code == 200 and "text/html" in q.headers["content-type"]
    assert "Koffi Yao" in q.text and "Aya Kouassi" in q.text and r["quittances"][0] in q.text and "mandataire Agence Plateau" in q.text
    assert "FCFA" in q.text and "XOF" not in q.text
    assert "default-src 'none'" in q.headers["content-security-policy"]
    assert client.get(f"/api/location/echeances/{e2['id']}/quittance", headers=L["locataire"]).status_code == 400
    assert client.get(f"/api/location/echeances/{e1['id']}/quittance", headers=L["autre"]).status_code == 404

    # listes et tableau de bord
    assert [b["reference"] for b in client.get("/api/location/baux", headers=L["locataire"]).json()] == [bail["reference"]]
    assert client.get("/api/location/baux", headers=L["autre"]).json() == []
    assert client.get("/api/location/baux", headers=L["proprio"]).json()[0]["je_gere"] is True
    tdb = client.get(f"/api/location/tableau-de-bord?organisation_id={L['org']}", headers=L["agent"]).json()
    assert tdb["baux_actifs"] == 1 and tdb["attendu_mois"] == 265000 and tdb["encaisse_mois"] == 0
    assert tdb["impaye_total"] == total - montant

    # résiliation : impossible avant la fin d'une échéance déjà émise ; le bien redevient disponible
    assert client.post(f"/api/location/baux/{bail['id']}/resilier", headers=L["agent"],
                       json={"date_fin": ech[-1]["debut"], "motif": "Départ du locataire"}).status_code == 400
    fin = ech[-1]["fin"]
    r = client.post(f"/api/location/baux/{bail['id']}/resilier", headers=L["agent"], json={"date_fin": fin, "motif": "Départ"})
    assert r.status_code == 200 and r.json()["statut"] == "resilie"
    assert len(r.json()["echeances"]) == 3          # les échéances émises restent dues


def test_bail_regles(client, location):
    L = location
    base = {"bien_id": L["bien"], "locataire_nom": "Aya Kouassi", "loyer_mensuel": "250000",
            "date_debut": date.today().isoformat()}
    # sans mandat ni propriété du bien : refusé
    assert client.post("/api/location/baux", headers=L["autre"], json=base).status_code == 403
    assert client.post("/api/location/baux", headers=L["agent"], json={**base, "loyer_mensuel": "0"}).status_code == 422
    assert client.post("/api/location/baux", headers=L["agent"], json={**base, "jour_echeance": 31}).status_code == 422
    assert client.post("/api/location/baux", headers=L["agent"], json={
        **base, "date_fin": (date.today() - timedelta(days=1)).isoformat()}).status_code == 422
    # bail sans compte bailleur : le nom du bailleur est demandé (il figure sur la quittance)
    r = client.post("/api/location/baux", headers=L["agent"], json=base)
    assert r.status_code == 400 and "bailleur" in r.json()["detail"]
    r = client.post("/api/location/baux", headers=L["agent"], json={**base, "bailleur_nom": "SCI Lagune"})
    assert r.status_code == 200 and r.json()["bailleur_nom"] == "SCI Lagune"
    # un bien en vente seulement n'est pas louable
    vente = client.post("/api/biens/", headers=L["agent"], json={"organisation_id": L["org"], "titre": "Terrain",
                                                                   "type_bien": "terrain", "mode": "vente"}).json()["id"]
    assert client.post("/api/location/baux", headers=L["agent"], json={**base, "bien_id": vente,
                                                                         "bailleur_nom": "X"}).status_code == 400


def test_planificateur_rappels_une_seule_fois(client, location):
    from database import SessionLocal
    from services import planificateur
    L = location
    bail = client.post("/api/location/baux", headers=L["agent"], json={
        "bien_id": L["bien"], "organisation_id": L["org"], "bailleur_user_id": L["pid"], "locataire_nom": "Aya Kouassi",
        "locataire_email": "locataire@x.ci", "loyer_mensuel": "100000",
        "date_debut": _mois(date.today(), -1).isoformat(), "jour_echeance": 1}).json()
    # relance CRM échue d'un agent
    cid = client.post(f"/api/crm/{L['org']}/clients", headers=L["agent"], json={"nom": "Traoré", "telephone": "0102"}).json()["id"]
    client.post(f"/api/crm/{L['org']}/relances", headers=L["agent"], json={
        "titre": "Rappeler pour la visite", "client_id": cid,
        "echeance": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()})
    client.post(f"/api/crm/{L['org']}/relances", headers=L["agent"], json={
        "titre": "Pas encore", "client_id": cid, "echeance": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()})

    premier = planificateur.executer_une_fois()
    attendu_retards = sum(1 for e in bail["echeances"] if e["statut"] == "en_retard")
    assert premier == {"loyers en retard": attendu_retards, "relances CRM": 1, "calendriers iCal": 0}
    assert attendu_retards >= 1
    assert planificateur.executer_une_fois() == {"loyers en retard": 0, "relances CRM": 0, "calendriers iCal": 0}   # jamais deux fois

    titres_loc = [n["titre"] for n in client.get("/api/notifications/", headers=L["locataire"]).json()["notifications"]]
    assert titres_loc.count("Loyer en retard") == attendu_retards
    titres_proprio = [n["titre"] for n in client.get("/api/notifications/", headers=L["proprio"]).json()["notifications"]]
    assert titres_proprio.count("Impayé de loyer") == attendu_retards
    agent_notifs = client.get("/api/notifications/", headers=L["agent"]).json()["notifications"]
    assert any(n["titre"] == "Relance à faire" and "Traoré" in n["texte"] for n in agent_notifs)
    assert any(n["titre"] == "Impayé de loyer" for n in agent_notifs)     # responsable de l'agence

    # un passage déjà en cours ailleurs (verrou pris) : rien n'est fait
    db = SessionLocal()
    from sqlalchemy import text
    db.execute(text("SELECT pg_advisory_lock(:v)"), {"v": planificateur.VERROU})
    try:
        import threading
        res = []
        t = threading.Thread(target=lambda: res.append(planificateur.executer_une_fois()))
        t.start()
        t.join()
        assert res == [{}]
    finally:
        db.execute(text("SELECT pg_advisory_unlock(:v)"), {"v": planificateur.VERROU})
        db.close()


def test_le_locataire_signale_un_probleme_et_le_gestionnaire_le_suit(client, location):
    L = location
    bail = client.post("/api/location/baux", headers=L["agent"], json={
        "bien_id": L["bien"], "organisation_id": L["org"], "locataire_nom": "Aya Kouassi", "locataire_email": "locataire@x.ci",
        "loyer_mensuel": "250000", "date_debut": date.today().replace(day=1).isoformat()}).json()["id"]
    r = client.post(f"/api/location/baux/{bail}/interventions", headers=L["locataire"],
                    json={"titre": "Fuite sous l'évier", "description": "Depuis ce matin", "priorite": "haute"})
    assert r.status_code == 200, r.text
    i = r.json()["id"]
    assert client.post(f"/api/location/baux/{bail}/interventions", headers=L["autre"], json={"titre": "Intrus"}).status_code == 404
    assert client.post(f"/api/location/baux/{bail}/interventions", headers=L["locataire"],
                       json={"titre": "Test", "priorite": "extreme"}).status_code == 400
    notifs = client.get("/api/notifications/", headers=L["agent"]).json()["notifications"]
    assert any(n["titre"] == "Problème signalé (haute)" for n in notifs)
    # le locataire ne pilote pas l'intervention ; le gestionnaire du bail si (bien sans bâtiment)
    assert client.post(f"/api/patrimoine/interventions/{i}/suivi", headers=L["locataire"], json={"statut": "en_cours"}).status_code == 403
    assert client.post(f"/api/patrimoine/interventions/{i}/suivi", headers=L["agent"],
                       json={"statut": "planifiee", "prestataire": "Plomberie Express"}).status_code == 200
    assert client.post(f"/api/patrimoine/interventions/{i}/suivi", headers=L["agent"],
                       json={"statut": "terminee", "rapport": "Joint remplacé", "cout": "15000"}).json()["statut"] == "terminee"
    liste = client.get(f"/api/location/baux/{bail}/interventions", headers=L["locataire"]).json()
    assert liste[0]["statut"] == "terminee" and liste[0]["rapport"] == "Joint remplacé" and liste[0]["prestataire"] == "Plomberie Express"
    assert any("Intervention" in n["titre"] for n in client.get("/api/notifications/", headers=L["locataire"]).json()["notifications"])
