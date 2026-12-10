from datetime import datetime, timedelta

from conftest import creer_utilisateur, creer_residence


def _notifs(client, h):
    return client.get("/api/notifications/", headers=h).json()


def test_cycle_de_reservation_notifie_les_bonnes_personnes(client):
    _, hp = creer_utilisateur(email="p@rezi.ci", role="proprietaire", prenom="Paul")
    rid = creer_residence(client, hp, titre="Villa Assinie")
    _, hl = creer_utilisateur(email="l@rezi.ci", prenom="Lea", nom="Bamba")
    resa = client.post("/api/reservations/", headers=hl, json=dict(residence_id=rid, date_debut="2030-01-10", date_fin="2030-01-12")).json()["id"]
    n = _notifs(client, hp)
    assert n["non_lues"] == 1 and n["notifications"][0]["type"] == "nouvelle_reservation"
    assert "Lea Bamba" in n["notifications"][0]["texte"] and n["notifications"][0]["donnees"]["reservation_id"] == resa
    assert _notifs(client, hl)["non_lues"] == 0
    client.put(f"/api/reservations/{resa}/statut?statut=confirmee", headers=hp)
    assert _notifs(client, hl)["notifications"][0]["type"] == "reservation_confirmee"
    # paiement simulé confirmé : locataire et propriétaire prévenus, marqué TEST
    p = client.post("/api/paiements/initier", headers=hl, json=dict(reservation_id=resa, operateur="wave", numero_telephone="0700000000")).json()
    client.get(f"/api/paiements/{p['paiement_id']}/statut", headers=hl)
    assert _notifs(client, hl)["notifications"][0]["titre"] == "Paiement confirmé (paiement de TEST)"
    assert _notifs(client, hp)["notifications"][0]["type"] == "paiement_recu"
    client.post(f"/api/reservations/{resa}/annuler", headers=hl)
    assert _notifs(client, hp)["notifications"][0]["titre"] == "Réservation annulée par le client"


def test_lecture_des_notifications(client):
    _, hp = creer_utilisateur(email="p@rezi.ci", role="proprietaire")
    rid = creer_residence(client, hp)
    for i in range(2):
        _, hl = creer_utilisateur(email=f"l{i}@rezi.ci")
        client.post("/api/reservations/", headers=hl, json=dict(residence_id=rid, date_debut=f"2030-0{i + 1}-10", date_fin=f"2030-0{i + 1}-12"))
    n = _notifs(client, hp)
    assert n["non_lues"] == 2
    _, autre = creer_utilisateur(email="x@rezi.ci")
    assert client.post(f"/api/notifications/{n['notifications'][0]['id']}/lue", headers=autre).status_code == 404
    client.post(f"/api/notifications/{n['notifications'][0]['id']}/lue", headers=hp)
    assert _notifs(client, hp)["non_lues"] == 1
    client.post("/api/notifications/tout-lu", headers=hp)
    assert _notifs(client, hp)["non_lues"] == 0


def test_notification_recue_en_direct_par_websocket(client):
    puid, hp = creer_utilisateur(email="p@rezi.ci", role="proprietaire")
    rid = creer_residence(client, hp)
    _, hl = creer_utilisateur(email="l@rezi.ci")
    jeton = hp["Authorization"].split()[1]
    with client.websocket_connect(f"/api/messages/ws/{puid}?token={jeton}") as ws:
        client.post("/api/reservations/", headers=hl, json=dict(residence_id=rid, date_debut="2030-01-10", date_fin="2030-01-12"))
        m = ws.receive_json()
        assert m["type"] == "notification" and m["type_notif"] == "nouvelle_reservation"
        assert m["titre"] == "Nouvelle demande de réservation"


def test_websocket_refuse_lecture_conversation_d_autrui(client):
    a, ha = creer_utilisateur(email="a@x.ci")
    b, hb = creer_utilisateur(email="b@x.ci")
    c, hc = creer_utilisateur(email="c@x.ci")
    conv = client.post(f"/api/messages/conversations?other_user_id={b}", headers=ha).json()["id"]
    with client.websocket_connect(f"/api/messages/ws/{a}?token={ha['Authorization'].split()[1]}") as ws:
        ws.send_json({"type": "message", "conversation_id": conv, "contenu": "secret"})
        ws.receive_json()
    # c tente de marquer lus les messages de la conversation a-b et d'y écrire
    with client.websocket_connect(f"/api/messages/ws/{c}?token={hc['Authorization'].split()[1]}") as ws:
        ws.send_json({"type": "read", "conversation_id": conv})
        ws.send_json({"type": "message", "conversation_id": conv, "contenu": "intrus"})
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
    convs = client.get("/api/messages/conversations", headers=hb).json()
    assert convs[0]["non_lus"] == 1 and convs[0]["dernier_message"] == "secret"
    assert client.post(f"/api/messages/conversations?other_user_id={a}", headers=ha).status_code == 400
    assert client.post("/api/messages/conversations?other_user_id=999999", headers=ha).status_code == 404


def test_websocket_donnee_invalide_ferme_proprement(client):
    from routers.messages import manager
    a, ha = creer_utilisateur(email="a@x.ci")
    with client.websocket_connect(f"/api/messages/ws/{a}?token={ha['Authorization'].split()[1]}") as ws:
        ws.send_text("pas du json")
    assert not manager.is_online(a)


def test_avis_et_decision_admin_notifies(client):
    from database import SessionLocal
    from models.reservation import Reservation
    puid, hp = creer_utilisateur(email="p@rezi.ci", role="proprietaire")
    rid = creer_residence(client, hp)
    uid, hl = creer_utilisateur(email="l@rezi.ci", prenom="Ama")
    db = SessionLocal()
    db.add(Reservation(usager_id=uid, residence_id=rid, date_debut=datetime.now() - timedelta(days=4),
                       date_fin=datetime.now() - timedelta(days=2), prix_total=1, statut="terminee"))
    db.commit()
    db.close()
    client.post(f"/api/residences/{rid}/avis", headers=hl, json={"note": 5, "texte": "Parfait"})
    assert _notifs(client, hp)["notifications"][0]["texte"] == "Ama a noté « Studio Cocody » 5/5"
    _, admin = creer_utilisateur(email="admin@x.ci", role="admin")
    client.post("/api/users/demande-proprietaire", headers=hl, json={"ville": "Abidjan"})
    d = client.get("/api/users/demandes-proprietaire", headers=admin).json()[0]
    client.post(f"/api/users/demandes-proprietaire/{d['id']}/refuser", headers=admin)
    assert _notifs(client, hl)["notifications"][0]["titre"] == "Demande propriétaire refusée"
