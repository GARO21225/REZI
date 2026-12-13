"""Appels audio / vidéo intégrés : mise en relation réservée aux deux participants, trace dans la conversation."""
from conftest import creer_utilisateur


def _ws(client, uid, h):
    return client.websocket_connect(f"/api/messages/ws/{uid}?token={h['Authorization'].split()[1]}")


def _attendre(ws, type_, n=20):
    for _ in range(n):
        d = ws.receive_json()
        if d.get("type") == type_:
            return d
    raise AssertionError(f"{type_} non reçu")


def test_appel_complet_entre_deux_personnes(client, monkeypatch):
    monkeypatch.setenv("TURN_SECRET", "secret-test")
    monkeypatch.setenv("TURN_HOST", "turn.rezi.test")
    a, ha = creer_utilisateur(email="appel-a@x.ci", prenom="Awa")
    b, hb = creer_utilisateur(email="appel-b@x.ci", prenom="Bakary")
    c, hc = creer_utilisateur(email="appel-c@x.ci", prenom="Chantal")
    conv = client.post(f"/api/messages/conversations?other_user_id={b}", headers=ha).json()["id"]
    # une personne étrangère à la conversation ne peut pas appeler
    assert client.post("/api/appels/", headers=hc, json={"conversation_id": conv}).status_code in (403, 404)
    with _ws(client, a, ha) as wa, _ws(client, b, hb) as wb, _ws(client, c, hc) as wc:
        r = client.post("/api/appels/", headers=ha, json={"conversation_id": conv, "video": True})
        assert r.status_code == 200, r.text
        appel = r.json()["appel_id"]
        ice = r.json()["ice_servers"]
        assert ice[0]["urls"][0] == "stun:turn.rezi.test:3478" and ice[1]["username"].endswith(f":{a}")
        entrant = _attendre(wb, "appel.entrant")
        assert entrant["appel_id"] == appel and entrant["de"]["nom"].startswith("Awa") and entrant["video"] is True
        # un second appel pendant celui-ci : refusé
        assert client.post("/api/appels/", headers=hb, json={"conversation_id": conv}).status_code == 409
        # un intrus ne peut rien relayer
        wc.send_json({"type": "appel.signal", "appel_id": appel, "donnees": {"sdp": {"type": "offer", "sdp": "x"}}})
        wb.send_json({"type": "appel.accepter", "appel_id": appel})
        assert _attendre(wa, "appel.accepte")["appel_id"] == appel
        wa.send_json({"type": "appel.signal", "appel_id": appel, "donnees": {"sdp": {"type": "offer", "sdp": "v=0"}}})
        sig = _attendre(wb, "appel.signal")
        assert sig["donnees"]["sdp"]["sdp"] == "v=0"          # celui d'Awa, pas celui de l'intrus
        wb.send_json({"type": "appel.raccrocher", "appel_id": appel})
        assert _attendre(wa, "appel.fin")["raison"] == "termine"
    msgs = client.get(f"/api/messages/conversations/{conv}/messages", headers=ha).json()
    assert any(m["type"] == "systeme" and m["contenu"].startswith("📞 Appel vidéo") for m in msgs)


def test_appel_refuse_et_groupe(client):
    a, ha = creer_utilisateur(email="appel-d@x.ci", prenom="Didier")
    b, hb = creer_utilisateur(email="appel-e@x.ci", prenom="Elise")
    creer_utilisateur(email="appel-f@x.ci", prenom="Fanta")
    conv = client.post(f"/api/messages/conversations?other_user_id={b}", headers=ha).json()["id"]
    with _ws(client, a, ha) as wa, _ws(client, b, hb) as wb:
        appel = client.post("/api/appels/", headers=ha, json={"conversation_id": conv, "video": False}).json()["appel_id"]
        _attendre(wb, "appel.entrant")
        wb.send_json({"type": "appel.refuser", "appel_id": appel})
        assert _attendre(wa, "appel.fin")["raison"] == "refuse"
    msgs = client.get(f"/api/messages/conversations/{conv}/messages", headers=ha).json()
    assert any(m["contenu"] == "📞 Appel audio refusé" for m in msgs)
    g = client.post("/api/messages/groupes", headers=ha, json={"titre": "Copro", "emails": ["appel-e@x.ci", "appel-f@x.ci"]}).json()
    r = client.post("/api/appels/", headers=ha, json={"conversation_id": g["id"]})
    assert r.status_code == 400 and "groupe" in r.json()["detail"]
