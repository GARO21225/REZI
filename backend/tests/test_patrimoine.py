import pytest

from conftest import creer_utilisateur


@pytest.fixture
def immeuble(client):
    _, gest = creer_utilisateur(email="gest@syndic.ci")
    _, tech = creer_utilisateur(email="tech@syndic.ci")
    org = client.post("/api/organisations/", headers=gest, json={"nom": "Syndic Plateau", "type": "syndic"}).json()["id"]
    client.post(f"/api/organisations/{org}/membres", headers=gest, json={"email": "tech@syndic.ci", "role": "agent"})
    bat = client.post("/api/biens/structure/batiments", headers=gest, json={"organisation_id": org, "nom": "Tour Ivoire",
                                                                            "modele_3d_url": "https://maquettes.example/tour.glb"}).json()
    niv = client.post(f"/api/biens/structure/batiments/{bat['id']}/niveaux", headers=gest, json={"numero": 2}).json()["niveaux"][0]["id"]
    lot = client.post(f"/api/biens/structure/batiments/{bat['id']}/lots", headers=gest, json={"reference": "B-21", "niveau_id": niv}).json()["lots"][0]["id"]
    # un propriétaire occupant possède le lot B-21
    oid, occ = creer_utilisateur(email="occupant@x.ci")
    from database import SessionLocal
    from modules.biens.models import Bien
    db = SessionLocal()
    db.add(Bien(reference="RZ-TEST-000001", titre="Appartement B-21", type_bien="appartement", categorie="residentiel",
                mode="location", statut="loue", batiment_id=bat["id"], lot_id=lot, proprietaire_user_id=oid, devise="XOF"))
    db.commit()
    db.close()
    return org, gest, tech, occ, bat["id"], niv, lot


def test_jumeau_numerique_complet(client, immeuble):
    org, gest, tech, occ, bat, niv, lot = immeuble
    clim = client.post(f"/api/patrimoine/batiments/{bat}/equipements", headers=gest, json={
        "categorie": "climatisation", "nom": "Split salon B-21", "lot_id": lot, "garantie_jusqu_au": "2020-01-01",
        "position_3d": {"x": 12.5, "y": 3, "z": 7.2}}).json()
    asc = client.post(f"/api/patrimoine/batiments/{bat}/equipements", headers=gest, json={
        "categorie": "ascenseur", "nom": "Ascenseur principal", "niveau_id": niv, "etat": "a_surveiller"}).json()
    assert clim["garantie_active"] is False
    # l'occupant signale une panne urgente : l'équipement passe défaillant, le syndic est prévenu
    i = client.post(f"/api/patrimoine/batiments/{bat}/interventions", headers=occ, json={
        "titre": "Climatiseur ne refroidit plus", "priorite": "urgente", "lot_id": lot, "equipement_id": clim["id"]}).json()
    assert client.get("/api/notifications/", headers=gest).json()["notifications"][0]["titre"] == "Intervention urgente"
    assert client.post(f"/api/patrimoine/interventions/{i['id']}/suivi", headers=occ, json={"statut": "terminee", "rapport": "x"}).status_code == 403
    client.post(f"/api/patrimoine/interventions/{i['id']}/suivi", headers=gest, json={"statut": "planifiee", "assigne_a": 2,
                                                                                     "prestataire": "FroidCI", "date_prevue": "2030-01-05T09:00:00Z"})
    jum = client.get(f"/api/patrimoine/batiments/{bat}/jumeau", headers=gest).json()
    assert jum["modele_3d_url"].endswith(".glb") and jum["indicateurs"]["defaillants"] == 1
    assert jum["indicateurs"]["urgentes"] == 1 and jum["indicateurs"]["a_surveiller"] == 1
    assert jum["equipements_par_emplacement"][f"lot:{lot}"][0]["position_3d"] == {"x": 12.5, "y": 3, "z": 7.2}
    assert jum["biens"][0]["titre"] == "Appartement B-21"
    # le technicien assigné clôt avec un rapport ; l'équipement redevient « bon »
    assert client.post(f"/api/patrimoine/interventions/{i['id']}/suivi", headers=tech, json={"statut": "terminee"}).status_code == 400
    r = client.post(f"/api/patrimoine/interventions/{i['id']}/suivi", headers=tech, json={
        "statut": "terminee", "rapport": "Recharge de gaz R410A", "cout": "45000", "etat_equipement_apres": "bon"}).json()
    assert r["date_realisation"] and r["cout"] == 45000
    jum = client.get(f"/api/patrimoine/batiments/{bat}/jumeau", headers=gest).json()
    assert jum["indicateurs"]["defaillants"] == 0 and jum["indicateurs"]["cout_maintenance_annee"] == 45000
    assert client.get("/api/notifications/", headers=occ).json()["notifications"][0]["titre"] == "Intervention terminee"
    # historique d'un équipement
    assert [x["titre"] for x in client.get(f"/api/patrimoine/batiments/{bat}/interventions?equipement_id={clim['id']}", headers=gest).json()] == \
        ["Climatiseur ne refroidit plus"]
    assert asc["etat"] == "a_surveiller"


def test_droits_du_jumeau(client, immeuble):
    org, gest, tech, occ, bat, niv, lot = immeuble
    _, inconnu = creer_utilisateur(email="x@x.ci")
    assert client.get(f"/api/patrimoine/batiments/{bat}/equipements", headers=inconnu).status_code == 404
    assert client.post(f"/api/patrimoine/batiments/{bat}/interventions", headers=inconnu, json={"titre": "Fuite"}).status_code == 404
    assert client.post(f"/api/patrimoine/batiments/{bat}/equipements", headers=occ, json={"categorie": "pompe_surpresseur", "nom": "Pompe"}).status_code == 403
    assert client.get(f"/api/patrimoine/batiments/{bat}/jumeau", headers=occ).status_code == 403
    # l'occupant ne voit que ses propres demandes
    client.post(f"/api/patrimoine/batiments/{bat}/interventions", headers=gest, json={"titre": "Contrôle incendie annuel"})
    client.post(f"/api/patrimoine/batiments/{bat}/interventions", headers=occ, json={"titre": "Fuite salle de bain", "lot_id": lot})
    assert [x["titre"] for x in client.get(f"/api/patrimoine/batiments/{bat}/interventions", headers=occ).json()] == ["Fuite salle de bain"]
    assert len(client.get(f"/api/patrimoine/batiments/{bat}/interventions", headers=tech).json()) == 2
    # emplacement et valeurs contrôlés
    assert client.post(f"/api/patrimoine/batiments/{bat}/equipements", headers=gest, json={"categorie": "fusee", "nom": "X"}).status_code == 422
    assert client.post(f"/api/patrimoine/batiments/{bat}/equipements", headers=gest, json={"categorie": "autre", "nom": "Xx", "lot_id": 9999}).status_code == 400
    assert client.post(f"/api/patrimoine/batiments/{bat}/equipements", headers=gest, json={"categorie": "autre", "nom": "Xx", "position_3d": {"x": "a"}}).status_code == 422
