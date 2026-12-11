"""Ce que l'utilisateur peut supprimer lui-même (comme sur les plateformes de réservation grand public)."""
from conftest import creer_utilisateur, creer_residence
from test_messagerie_v2 import _ws
from test_metier import _sejour_termine


def test_hote_modifie_puis_supprime_son_annonce(client):
    uid, h = creer_utilisateur(email="hote@rezi.ci", role="proprietaire")
    _, autre = creer_utilisateur(email="intrus@rezi.ci")
    rid = creer_residence(client, h, titre="Studio Cocody")
    maj = client.put(f"/api/residences/{rid}", headers=h, data={"titre": "Studio Cocody rénové", "ville": "Bingerville",
                                                                "capacite": "3", "nb_chambres": "2", "prix_par_nuit": "25000"})
    assert maj.status_code == 200 and maj.json()["titre"] == "Studio Cocody rénové" and maj.json()["ville"] == "Bingerville"
    bien = [b for b in client.get("/api/biens/?mode=location_saisonniere").json() if b["residence_id"] == rid][0]
    assert bien["titre"] == "Studio Cocody rénové" and bien["ville"] == "Bingerville"   # la fiche bien suit
    assert client.put(f"/api/residences/{rid}", headers=h, data={"capacite": "0"}).status_code == 400
    assert client.put(f"/api/residences/{rid}", headers=autre, data={"titre": "Piratage"}).status_code == 403
    assert client.delete(f"/api/residences/{rid}", headers=autre).status_code == 403
    assert client.delete(f"/api/residences/{rid}", headers=h).status_code == 200
    assert client.get(f"/api/residences/{rid}").status_code == 404


def test_notifications_supprimees_une_par_une_ou_toutes(client):
    from database import SessionLocal
    from models.notification import Notification
    uid, h = creer_utilisateur(email="n@rezi.ci")
    autre, ha = creer_utilisateur(email="n2@rezi.ci")
    db = SessionLocal()
    for i in range(3):
        db.add(Notification(user_id=uid, type="info", titre=f"N{i}", texte="m"))
    db.add(Notification(user_id=autre, type="info", titre="A", texte="m"))
    db.commit()
    ids = [n["id"] for n in client.get("/api/notifications/", headers=h).json()["notifications"]]
    assert client.delete(f"/api/notifications/{ids[0]}", headers=ha).status_code == 404     # pas la sienne
    assert client.delete(f"/api/notifications/{ids[0]}", headers=h).status_code == 200
    assert len(client.get("/api/notifications/", headers=h).json()["notifications"]) == 2
    assert client.delete("/api/notifications/", headers=h).status_code == 200
    assert client.get("/api/notifications/", headers=h).json()["notifications"] == []
    assert len(client.get("/api/notifications/", headers=ha).json()["notifications"]) == 1   # celles des autres restent
    db.close()


def test_supprimer_un_message_et_une_conversation_pour_soi(client):
    a, ha = creer_utilisateur(email="a@x.ci", prenom="Awa")
    b, hb = creer_utilisateur(email="b@x.ci", prenom="Bakary")
    conv = client.post(f"/api/messages/conversations?other_user_id={b}", headers=ha).json()
    cid = conv.get("id") or conv.get("conversation_id")
    with _ws(client, a, ha) as ws_a:
        for texte in ("Bonjour", "Mon numéro : 07 00 00 00"):
            ws_a.send_json({"type": "message", "conversation_id": cid, "contenu": texte})
            r = ws_a.receive_json()
            while r.get("type") != "message":
                r = ws_a.receive_json()
    msgs = client.get(f"/api/messages/conversations/{cid}/messages", headers=hb).json()
    numero = [m for m in msgs if "07 00" in m["contenu"]][0]
    assert client.delete(f"/api/messages/{numero['id']}", headers=hb).status_code == 403     # pas le sien
    assert client.delete(f"/api/messages/{numero['id']}", headers=ha).status_code == 200
    textes = [m["contenu"] for m in client.get(f"/api/messages/conversations/{cid}/messages", headers=hb).json()]
    assert "Mon numéro : 07 00 00 00" not in textes and "🚫 Message supprimé" in textes
    # B supprime la conversation pour lui : A la garde
    assert client.delete(f"/api/messages/conversations/{cid}", headers=hb).status_code == 200
    assert client.get("/api/messages/conversations", headers=hb).json() == []
    assert len(client.get("/api/messages/conversations", headers=ha).json()) == 1
    # un nouveau message la fait réapparaître, sans l'ancien historique
    with _ws(client, a, ha) as ws_a:
        ws_a.send_json({"type": "message", "conversation_id": cid, "contenu": "Vous êtes là ?"})
        r = ws_a.receive_json()
        while r.get("type") != "message":
            r = ws_a.receive_json()
    assert len(client.get("/api/messages/conversations", headers=hb).json()) == 1
    assert [m["contenu"] for m in client.get(f"/api/messages/conversations/{cid}/messages", headers=hb).json()] == ["Vous êtes là ?"]


def test_l_auteur_retire_son_avis_et_la_note_est_recalculee(client):
    _, hp = creer_utilisateur(email="p@rezi.ci", role="proprietaire")
    rid = creer_residence(client, hp)
    uid, h = creer_utilisateur(email="v@rezi.ci")
    _sejour_termine(rid, uid)
    client.post(f"/api/residences/{rid}/avis", headers=h, json={"note": 2, "texte": "Bof"})
    avis = client.get(f"/api/residences/{rid}/avis").json()[0]
    assert avis["user_id"] == uid
    assert client.delete(f"/api/reservations/avis/{avis['id']}", headers=hp).status_code == 403   # l'hôte ne peut pas
    assert client.delete(f"/api/reservations/avis/{avis['id']}", headers=h).status_code == 200
    r = client.get(f"/api/residences/{rid}").json()
    assert r["nb_avis"] == 0 and r["note_moyenne"] == 0
