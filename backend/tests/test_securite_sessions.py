import re

from conftest import creer_utilisateur, creer_residence


def test_connexion_bloquee_apres_10_echecs(client):
    creer_utilisateur(email="cible@rezi.ci", mdp="lebonmotdepasse")
    codes = [client.post("/api/auth/login", data=dict(username="cible@rezi.ci", password=f"faux{i}")).status_code for i in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    # même le bon mot de passe est refusé pendant la fenêtre (pas d'oracle pour l'attaquant)
    assert client.post("/api/auth/login", data=dict(username="cible@rezi.ci", password="lebonmotdepasse")).status_code == 429
    # un autre compte n'est pas touché
    creer_utilisateur(email="autre@rezi.ci", mdp="motdepasse")
    assert client.post("/api/auth/login", data=dict(username="autre@rezi.ci", password="motdepasse")).status_code == 200


def test_succes_efface_les_echecs(client):
    creer_utilisateur(email="u@rezi.ci", mdp="motdepasse")
    for i in range(9):
        client.post("/api/auth/login", data=dict(username="u@rezi.ci", password="faux"))
    assert client.post("/api/auth/login", data=dict(username="u@rezi.ci", password="motdepasse")).status_code == 200
    for i in range(9):
        assert client.post("/api/auth/login", data=dict(username="u@rezi.ci", password="faux")).status_code == 401


def test_limite_par_ip_derriere_nginx(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", True)
    codes = [client.post("/api/auth/login", headers={"X-Real-IP": "10.0.0.9"},
                         data=dict(username=f"x{i}@rezi.ci", password="faux")).status_code for i in range(51)]
    assert codes[-1] == 429 and codes[-2] == 401
    # une autre adresse n'est pas bloquée
    assert client.post("/api/auth/login", headers={"X-Real-IP": "10.0.0.10"},
                       data=dict(username="y@rezi.ci", password="faux")).status_code == 401


def test_demandes_de_code_limitees(client, emails):
    creer_utilisateur(email="v@rezi.ci")
    codes = [client.post("/api/auth/forgot-password", json={"email": "v@rezi.ci"}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429] and len(emails) == 5


def test_changement_de_mot_de_passe_ferme_les_autres_sessions(client):
    _, h_autre_appareil = creer_utilisateur(mdp="motdepasse")
    connexion = client.post("/api/auth/login", data=dict(username="a@rezi.ci", password="motdepasse")).json()
    h = {"Authorization": "Bearer " + connexion["access_token"]}
    r = client.post("/api/auth/change-password", headers=h, json={"ancien_mot_de_passe": "motdepasse", "nouveau_mot_de_passe": "nouveaumdp"})
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=h_autre_appareil).status_code == 401
    assert client.get("/api/auth/me", headers=h).status_code == 401  # ancien jeton de cet appareil aussi
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + r.json()["access_token"]}).status_code == 200


def test_reinitialisation_ferme_les_sessions(client, emails):
    _, h = creer_utilisateur(email="v@rezi.ci")
    client.post("/api/auth/forgot-password", json={"email": "v@rezi.ci"})
    code = re.search(r">(\d{6})<", emails[-1]["html"]).group(1)
    client.post("/api/auth/reset-password", json={"email": "v@rezi.ci", "code": code, "nouveau_mot_de_passe": "nouveaumdp"})
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_deconnecter_partout(client):
    _, h = creer_utilisateur()
    assert client.post("/api/auth/logout-all", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_websocket_refuse_jeton_revoque(client):
    import pytest
    from starlette.websockets import WebSocketDisconnect
    uid, h = creer_utilisateur()
    jeton = h["Authorization"].split()[1]
    with client.websocket_connect(f"/api/messages/ws/{uid}?token={jeton}") as ws:
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
    client.post("/api/auth/logout-all", headers=h)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/api/messages/ws/{uid}?token={jeton}") as ws:
            ws.receive_json()


def test_publication_d_annonces_limitee(client):
    _, h = creer_utilisateur()
    for i in range(20):
        creer_residence(client, h, titre=f"Annonce {i}")
    r = client.post("/api/residences/", headers=h, data=dict(titre="t", adresse="a", latitude="5", longitude="-4",
                    type_logement="studio", prix_par_nuit="1000"),
                    files={"photo_facade": ("x.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 10, "image/png")})
    assert r.status_code == 429
