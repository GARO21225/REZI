"""Pièces d'identité : envoi privé, contrôle par un administrateur, motif de refus montré à la personne."""
from conftest import creer_utilisateur, PNG


def test_circuit_complet_de_verification(client):
    uid, h = creer_utilisateur(email="v@rezi.ci", prenom="Awa")
    _, autre = creer_utilisateur(email="o@rezi.ci")
    _, admin = creer_utilisateur(email="admin@rezi.ci", role="admin")
    assert client.get("/api/users/me/pieces", headers=h).json()["statut"] == "aucune"
    # refus d'un fichier qui n'est pas une image / un PDF
    assert client.post("/api/users/me/pieces", headers=h, data={"type": "carte_identite"},
                       files={"fichier": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 400
    r = client.post("/api/users/me/pieces", headers=h, data={"type": "carte_identite"}, files={"fichier": ("cni.png", PNG, "image/png")})
    assert r.status_code == 200 and r.json()["statut"] == "a_verifier" and r.json()["pieces"]["carte_identite"] is True
    # privée : ni un autre utilisateur, ni une adresse publique ; la personne et l'admin seulement
    assert client.get(f"/api/admin/pieces/{uid}/carte_identite", headers=autre).status_code == 403
    assert client.get("/api/users/me/pieces/carte_identite", headers=h).content == PNG
    a_verifier = client.get("/api/admin/pieces", headers=admin).json()
    assert [x["id"] for x in a_verifier] == [uid]
    assert client.get(f"/api/admin/pieces/{uid}/carte_identite", headers=admin).content == PNG
    # l'admin est prévenu
    titres = [n["titre"] for n in client.get("/api/notifications/", headers=admin).json()["notifications"]]
    assert "Pièce à vérifier" in titres
    # refus sans motif impossible ; refus motivé → la personne voit le motif
    assert client.post(f"/api/admin/pieces/{uid}/decision", headers=admin, json={"decision": "refuser"}).status_code == 400
    client.post(f"/api/admin/pieces/{uid}/decision", headers=admin, json={"decision": "refuser", "motif": "Photo floue"})
    etat = client.get("/api/users/me/pieces", headers=h).json()
    assert etat["statut"] == "refusee" and etat["motif"] == "Photo floue"
    # nouvel envoi puis validation
    client.post("/api/users/me/pieces", headers=h, data={"type": "carte_identite"}, files={"fichier": ("cni.png", PNG, "image/png")})
    assert client.post(f"/api/admin/pieces/{uid}/decision", headers=admin, json={"decision": "valider"}).status_code == 200
    me = client.get("/api/auth/me", headers=h).json()
    assert me["pieces_statut"] == "verifiee" and me["documents_verified"] is True
    assert client.post(f"/api/admin/pieces/{uid}/decision", headers=autre, json={"decision": "valider"}).status_code == 403
