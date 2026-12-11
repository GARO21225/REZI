import sqlalchemy as sa

from conftest import creer_utilisateur, alembic_upgrade, creer_base, supprimer_base, _SUFFIXE

PDF = b"%PDF-1.4\n" + b"2" * 40


def _ws(client, uid, h):
    return client.websocket_connect(f"/api/messages/ws/{uid}?token={h['Authorization'].split()[1]}")


def test_groupe_messages_lecture_et_participants(client):
    a, ha = creer_utilisateur(email="a@x.ci", prenom="Awa")
    b, hb = creer_utilisateur(email="b@x.ci", prenom="Bakary")
    c, hc = creer_utilisateur(email="c@x.ci", prenom="Chantal")
    d, hd = creer_utilisateur(email="d@x.ci", prenom="Didier")
    assert client.post("/api/messages/groupes", headers=ha, json={"titre": "Copropriété", "emails": ["b@x.ci", "inconnu@x.ci"]}).status_code == 404
    g = client.post("/api/messages/groupes", headers=ha, json={"titre": "Copropriété Les Palmiers", "emails": ["b@x.ci", "c@x.ci"]}).json()
    assert sorted(g["participants"]) == sorted([a, b, c])
    with _ws(client, a, ha) as ws_a, _ws(client, b, hb) as ws_b:
        ws_a.send_json({"type": "message", "conversation_id": g["id"], "contenu": "Réunion samedi 10 h"})
        recu = ws_b.receive_json()
        while recu.get("type") != "message":
            recu = ws_b.receive_json()
        assert recu["contenu"] == "Réunion samedi 10 h" and recu["sender_nom"].startswith("Awa")
    convs_c = client.get("/api/messages/conversations", headers=hc).json()
    assert convs_c[0]["type"] == "groupe" and convs_c[0]["titre"] == "Copropriété Les Palmiers" and convs_c[0]["non_lus"] == 2  # système + message
    client.get(f"/api/messages/conversations/{g['id']}/messages", headers=hc)
    assert client.get("/api/messages/conversations", headers=hc).json()[0]["non_lus"] == 0
    assert client.get("/api/messages/conversations", headers=hb).json()[0]["non_lus"] == 2              # la lecture est par personne
    # D n'est pas membre ; seul l'admin du groupe ajoute ou retire
    assert client.get(f"/api/messages/conversations/{g['id']}/messages", headers=hd).status_code == 404
    assert client.post(f"/api/messages/conversations/{g['id']}/participants", headers=hb, json={"email": "d@x.ci"}).status_code == 403
    assert client.post(f"/api/messages/conversations/{g['id']}/participants", headers=ha, json={"email": "d@x.ci"}).status_code == 200
    assert client.get(f"/api/messages/conversations/{g['id']}/messages", headers=hd).status_code == 200
    # C quitte le groupe : plus d'accès, l'historique reste pour les autres
    assert client.delete(f"/api/messages/conversations/{g['id']}/participants/{c}", headers=hc).status_code == 200
    assert client.get(f"/api/messages/conversations/{g['id']}/messages", headers=hc).status_code == 404
    textes = [m["contenu"] for m in client.get(f"/api/messages/conversations/{g['id']}/messages", headers=ha).json()]
    assert textes[-1] == "Chantal Kone a quitté le groupe." and "Réunion samedi 10 h" in textes
    noms = {p["nom"] for p in client.get(f"/api/messages/conversations/{g['id']}/participants", headers=ha).json()}
    assert noms == {"Awa Kone", "Bakary Kone", "Didier Kone"}


def test_pieces_jointes_recherche_et_visio(client):
    a, ha = creer_utilisateur(email="a@x.ci")
    b, hb = creer_utilisateur(email="b@x.ci")
    _, hx = creer_utilisateur(email="x@x.ci")
    conv = client.post(f"/api/messages/conversations?other_user_id={b}", headers=ha).json()["id"]
    m = client.post(f"/api/messages/conversations/{conv}/fichiers", headers=ha,
                    files={"fichier": ("plan-villa.pdf", PDF, "application/pdf")}).json()
    assert m["type"] == "fichier" and m["fichier"]["nom"] == "plan-villa.pdf"
    assert client.get(f"/api/messages/conversations/{conv}/fichiers/{m['id']}", headers=hb).content == PDF
    assert client.get(f"/api/messages/conversations/{conv}/fichiers/{m['id']}", headers=hx).status_code == 404
    assert client.post(f"/api/messages/conversations/{conv}/fichiers", headers=ha,
                       files={"fichier": ("virus.exe", b"MZ", "application/octet-stream")}).status_code == 400
    with _ws(client, a, ha) as ws:
        ws.send_json({"type": "message", "conversation_id": conv, "contenu": "Le titre foncier est prêt"})
        ws.receive_json()
    assert [r["contenu"] for r in client.get("/api/messages/recherche?q=titre foncier", headers=hb).json()] == ["Le titre foncier est prêt"]
    assert client.get("/api/messages/recherche?q=titre foncier", headers=hx).json() == []
    assert client.get("/api/messages/recherche?q=%25%25", headers=hb).json() == []        # jokers « % » échappés
    v = client.post(f"/api/messages/conversations/{conv}/visio", headers=ha).json()
    assert v["url"].startswith("https://meet.jit.si/REZI-") and len(v["url"]) > 40
    assert client.post(f"/api/messages/conversations/{conv}/visio", headers=hx).status_code == 404
    assert client.get("/api/messages/conversations", headers=hb).json()[0]["dernier_message"].startswith("Awa a lancé une visioconférence")
    assert client.delete(f"/api/messages/conversations/{conv}/participants/{a}", headers=ha).status_code == 400   # conversation directe


def test_migration_reprend_les_conversations_existantes():
    nom = f"rezi_test_{_SUFFIXE}_msg"
    url = creer_base(nom)
    try:
        alembic_upgrade(url, "017_sig")
        eng = sa.create_engine(url)
        with eng.begin() as c:
            c.execute(sa.text("INSERT INTO users (id, email, nom, prenom, hashed_password) VALUES (1,'a@x.ci','A','A','h'), (2,'b@x.ci','B','B','h')"))
            c.execute(sa.text("INSERT INTO conversations (id, user1_id, user2_id) VALUES (1, 1, 2)"))
            c.execute(sa.text("INSERT INTO messages (id, conversation_id, sender_id, contenu, lu) VALUES "
                              "(1, 1, 1, 'Bonjour', true), (2, 1, 2, 'Salut', true), (3, 1, 1, 'Dispo ?', false)"))
        alembic_upgrade(url)
        with eng.connect() as c:
            lignes = c.execute(sa.text("SELECT user_id, dernier_lu_id FROM participants_conversation ORDER BY user_id")).all()
            # A a lu jusqu'à son propre message 3 ; B a lu 1 et 2 mais pas le 3
            assert [tuple(x) for x in lignes] == [(1, 3), (2, 2)]
            assert c.execute(sa.text("SELECT type FROM conversations")).scalar() == "directe"
        eng.dispose()
    finally:
        supprimer_base(nom)


def test_support_vraie_conversation_avec_les_administrateurs(client):
    u, hu = creer_utilisateur(email="client@x.ci", prenom="Koffi")
    assert client.post("/api/messages/support", headers=hu).status_code == 503        # aucun administrateur : on le dit
    a1, ha1 = creer_utilisateur(email="admin1@rezi.ci", role="admin")
    c = client.post("/api/messages/support", headers=hu).json()
    assert client.post("/api/messages/support", headers=hu).json()["id"] == c["id"]   # toujours la même conversation
    a2, ha2 = creer_utilisateur(email="admin2@rezi.ci", role="admin")
    client.post("/api/messages/support", headers=hu)                                  # le nouvel administrateur la rejoint
    membres = {p["user_id"] for p in client.get(f"/api/messages/conversations/{c['id']}/participants", headers=hu).json()}
    assert membres == {u, a1, a2}
    with _ws(client, u, hu) as ws_u, _ws(client, a2, ha2) as ws_a:
        ws_u.send_json({"type": "message", "conversation_id": c["id"], "contenu": "Mon paiement n'apparaît pas"})
        recu = ws_a.receive_json()
        while recu.get("type") != "message":
            recu = ws_a.receive_json()
        assert recu["contenu"] == "Mon paiement n'apparaît pas"
    assert any(x["id"] == c["id"] for x in client.get("/api/messages/conversations", headers=ha1).json())
