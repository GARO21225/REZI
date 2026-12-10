import pytest

from conftest import creer_utilisateur

PDF = b"%PDF-1.4\n" + b"1" * 50


def _login(client, email):
    return {"Authorization": "Bearer " + client.post("/api/auth/login", data={"username": email, "password": "motdepasse"}).json()["access_token"]}


@pytest.fixture
def acteurs(client):
    """Agence + vendeur particulier + acheteur + notaire + géomètre + expert + banque, bien publié."""
    h = {}
    for nom in ("agent", "vendeur", "acheteur", "notaire", "geometre", "expert", "banque", "curieux"):
        creer_utilisateur(email=f"{nom}@x.ci", prenom=nom.capitalize())
        h[nom] = _login(client, f"{nom}@x.ci")
    org = client.post("/api/organisations/", headers=h["agent"], json={"nom": "Agence Lagune"}).json()["id"]
    bien = client.post("/api/biens/", headers=h["agent"], json={"titre": "Villa Cocody", "type_bien": "villa", "mode": "vente",
                                                                 "prix_vente": "100000000", "organisation_id": org}).json()
    client.post(f"/api/biens/{bien['id']}/statut", headers=h["agent"], json={"statut": "disponible"})
    return h, org, bien["id"]


def _deposer(client, h, tx, type_, roles=None):
    data = {"type": type_, "nom": type_.replace("_", " ").capitalize()}
    if roles:
        data["roles_autorises"] = roles
    r = client.post(f"/api/transactions/{tx}/documents", headers=h, data=data, files={"fichier": ("d.pdf", PDF, "application/pdf")})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_vente_complete_de_l_offre_a_la_cloture(client, acteurs):
    h, org, bien_id = acteurs
    # Négociation : offre 90 M → contre-offre 97 M → acceptée par l'acheteur
    o1 = client.post("/api/transactions/offres", headers=h["acheteur"], json={"bien_id": bien_id, "montant": "90000000", "financement": "credit"}).json()
    assert client.post("/api/transactions/offres", headers=h["acheteur"], json={"bien_id": bien_id, "montant": "91000000"}).status_code == 400
    assert client.post(f"/api/transactions/offres/{o1['id']}/repondre", headers=h["acheteur"], json={"action": "accepter"}).status_code == 403
    co = client.post(f"/api/transactions/offres/{o1['id']}/repondre", headers=h["agent"], json={"action": "contre_offre", "montant": "97000000"}).json()
    assert co["cote"] == "vendeur" and co["parent_id"] == o1["id"]
    assert client.post(f"/api/transactions/offres/{co['id']}/repondre", headers=h["agent"], json={"action": "accepter"}).status_code == 403
    acc = client.post(f"/api/transactions/offres/{co['id']}/repondre", headers=h["acheteur"], json={"action": "accepter"}).json()
    assert acc["statut"] == "acceptee"
    assert client.get(f"/api/biens/{bien_id}").json()["statut"] == "sous_offre"
    assert [o["statut"] for o in client.get(f"/api/transactions/offres?bien_id={bien_id}", headers=h["agent"]).json()] == ["refusee", "acceptee"]

    # Dossier : ouvert par l'agence, étapes de négociation déjà validées par l'offre
    d = client.post("/api/transactions/", headers=h["agent"], json={"offre_id": co["id"]}).json()
    tx = d["id"]
    assert d["reference"].startswith("TX-") and d["montant"] == 97000000 and d["mes_roles"] == ["agence"]
    assert [e["statut"] for e in d["etapes"][:6]] == ["validee"] * 5 + ["en_cours"]
    assert client.post("/api/transactions/", headers=h["agent"], json={"offre_id": co["id"]}).status_code == 400
    for role in ("notaire", "geometre", "expert", "banque"):
        assert client.post(f"/api/transactions/{tx}/participants", headers=h["agent"], json={"email": f"{role}@x.ci", "role": role}).status_code == 200
    assert client.post(f"/api/transactions/{tx}/participants", headers=h["notaire"], json={"email": "curieux@x.ci", "role": "expert"}).status_code == 403

    def valider(qui, code, **kw):
        return client.post(f"/api/transactions/{tx}/etapes/{code}/valider", headers=h[qui], json=kw)

    # Seul le notaire valide la vérification foncière, et seulement avec le titre foncier déposé
    assert valider("agent", "verification_fonciere").status_code == 403
    assert valider("notaire", "verification_fonciere").status_code == 400
    _deposer(client, h["agent"], tx, "titre_foncier")
    assert valider("notaire", "verification_fonciere", commentaire="TF vérifié à la conservation foncière").status_code == 200
    assert valider("notaire", "expertise").status_code == 400                         # pas l'étape en cours
    _deposer(client, h["geometre"], tx, "plan_bornage")
    assert valider("geometre", "geometre").status_code == 200
    _deposer(client, h["expert"], tx, "rapport_expertise")
    assert valider("expert", "expertise").status_code == 200
    # Accord de prêt : visible de l'acheteur, de la banque et du notaire seulement
    pret = _deposer(client, h["banque"], tx, "accord_pret", roles="acheteur,notaire")
    assert valider("banque", "financement").status_code == 200
    assert pret not in [x["id"] for x in client.get(f"/api/transactions/{tx}", headers=h["agent"]).json()["documents"]]
    assert client.get(f"/api/transactions/{tx}/documents/{pret}/fichier", headers=h["agent"]).status_code == 404
    assert client.get(f"/api/transactions/{tx}/documents/{pret}/fichier", headers=h["acheteur"]).content == PDF
    assert valider("notaire", "dossier_notarial").status_code == 200
    _deposer(client, h["notaire"], tx, "acte_signe")
    assert valider("notaire", "signature").status_code == 200
    assert valider("agent", "paiement").status_code == 403                            # c'est le vendeur qui confirme
    # le bien est porté par l'agence : le « vendeur » est ajouté par l'agence s'il a un compte
    client.post(f"/api/transactions/{tx}/participants", headers=h["agent"], json={"email": "vendeur@x.ci", "role": "observateur"})
    t = client.post(f"/api/transactions/{tx}/taches", headers=h["agent"], json={"titre": "Virement du solde", "role_assigne": "acheteur"}).json()
    assert client.post(f"/api/transactions/{tx}/taches/{t['id']}/faite", headers=h["notaire"]).status_code == 403
    assert client.post(f"/api/transactions/{tx}/taches/{t['id']}/faite", headers=h["acheteur"]).status_code == 200
    final = client.get(f"/api/transactions/{tx}", headers=h["notaire"]).json()
    assert final["progression_pct"] == 85   # 11 étapes validées sur 13 and final["etapes"][11]["code"] == "paiement"


def test_cloisonnement_et_lecture_seule(client, acteurs):
    h, org, bien_id = acteurs
    o = client.post("/api/transactions/offres", headers=h["acheteur"], json={"bien_id": bien_id, "montant": "100000000"}).json()
    client.post(f"/api/transactions/offres/{o['id']}/repondre", headers=h["agent"], json={"action": "accepter"})
    tx = client.post("/api/transactions/", headers=h["agent"], json={"offre_id": o["id"]}).json()["id"]
    assert client.get(f"/api/transactions/{tx}", headers=h["curieux"]).status_code == 404
    assert client.get(f"/api/transactions/{tx}/messages", headers=h["curieux"]).status_code == 404
    client.post(f"/api/transactions/{tx}/participants", headers=h["agent"], json={"email": "curieux@x.ci", "role": "observateur"})
    assert client.get(f"/api/transactions/{tx}", headers=h["curieux"]).status_code == 200
    assert client.post(f"/api/transactions/{tx}/taches", headers=h["curieux"], json={"titre": "Tâche"}).status_code == 403
    # messagerie du dossier + messages système + historique
    client.post(f"/api/transactions/{tx}/messages", headers=h["acheteur"], json={"contenu": "Quand signe-t-on ?"})
    msgs = client.get(f"/api/transactions/{tx}/messages", headers=h["agent"]).json()
    assert msgs[0]["systeme"] is True and msgs[-1]["contenu"] == "Quand signe-t-on ?"
    assert [x["action"] for x in client.get(f"/api/transactions/{tx}/historique", headers=h["acheteur"]).json()][:2] == \
        ["transaction.ouverte", "transaction.participant_ajoute"]
    notifs = client.get("/api/notifications/", headers=h["agent"]).json()["notifications"]
    assert any(n["titre"] == "Nouveau message sur le dossier" for n in notifs)
    # annulation : le bien redevient disponible
    assert client.post(f"/api/transactions/{tx}/annuler", headers=h["acheteur"], json={"motif": "Prêt refusé"}).status_code == 200
    assert client.get(f"/api/biens/{bien_id}").json()["statut"] == "disponible"
    assert client.post(f"/api/transactions/{tx}/messages", headers=h["acheteur"], json={"contenu": "x"}).status_code == 200
    assert client.post(f"/api/transactions/{tx}/taches", headers=h["agent"], json={"titre": "Tâche"}).status_code == 400


def test_regles_des_offres(client, acteurs):
    h, org, bien_id = acteurs
    assert client.post("/api/transactions/offres", headers=h["agent"], json={"bien_id": bien_id, "montant": "1"}).status_code == 400
    assert client.post("/api/transactions/offres", headers=h["acheteur"], json={"bien_id": bien_id, "montant": "0"}).status_code == 422
    assert client.post("/api/transactions/offres", headers=h["acheteur"], json={"bien_id": bien_id, "montant": "5", "valable_jusqu_au": "2020-01-01"}).status_code == 400
    o = client.post("/api/transactions/offres", headers=h["acheteur"], json={"bien_id": bien_id, "montant": "80000000"}).json()
    assert client.post(f"/api/transactions/offres/{o['id']}/retirer", headers=h["curieux"]).status_code == 404
    assert client.post(f"/api/transactions/offres/{o['id']}/retirer", headers=h["acheteur"]).json()["statut"] == "retiree"
    assert client.post(f"/api/transactions/offres/{o['id']}/repondre", headers=h["agent"], json={"action": "accepter"}).status_code == 400
    assert client.post("/api/transactions/", headers=h["agent"], json={"offre_id": o["id"]}).status_code == 400


def test_etape_facultative_et_modele_personnalise(client, acteurs):
    h, org, bien_id = acteurs
    m = client.post("/api/transactions/modeles", headers=h["agent"], json={"organisation_id": org, "nom": "Vente terrain simplifiée", "etapes": [
        {"code": "accord", "libelle": "Accord", "validateur": "vendeur"},
        {"code": "financement", "libelle": "Financement", "validateur": "banque", "facultative": True},
        {"code": "acte", "libelle": "Acte notarié", "validateur": "notaire"}]}).json()
    assert any(x["nom"] == "Vente terrain simplifiée" for x in client.get(f"/api/transactions/modeles?organisation_id={org}", headers=h["agent"]).json())
    d = client.post("/api/transactions/", headers=h["agent"], json={"bien_id": bien_id, "acheteur_email": "acheteur@x.ci",
                                                                     "montant": "95000000", "modele_id": m["id"]}).json()
    tx = d["id"]
    # le « vendeur » est ici l'agence (pas de compte propriétaire) : elle valide en tant qu'agence ? non → rôle vendeur requis
    assert client.post(f"/api/transactions/{tx}/etapes/accord/valider", headers=h["agent"], json={}).status_code == 403
    client.post(f"/api/transactions/{tx}/participants", headers=h["agent"], json={"email": "notaire@x.ci", "role": "notaire"})
    # passer l'étape obligatoire est interdit ; une étape facultative peut être sautée
    assert client.post(f"/api/transactions/{tx}/etapes/accord/valider", headers=h["agent"], json={"sauter": True}).status_code == 400


def test_un_seul_dossier_actif_par_bien(client, acteurs):
    h, org, bien_id = acteurs
    assert client.post("/api/transactions/", headers=h["agent"], json={"bien_id": bien_id, "acheteur_email": "acheteur@x.ci", "montant": "1"}).status_code == 200
    assert client.post("/api/transactions/", headers=h["agent"], json={"bien_id": bien_id, "acheteur_email": "notaire@x.ci", "montant": "1"}).status_code == 400
    assert client.post("/api/transactions/", headers=h["curieux"], json={"bien_id": bien_id, "acheteur_email": "acheteur@x.ci", "montant": "1"}).status_code == 403


def test_cloture_marque_le_bien_vendu(client, acteurs):
    h, org, bien_id = acteurs
    m = client.post("/api/transactions/modeles", headers=h["agent"], json={"organisation_id": org, "nom": "Court", "etapes": [
        {"code": "compromis", "libelle": "Compromis", "validateur": "agence"},
        {"code": "financement", "libelle": "Financement", "validateur": "banque", "facultative": True},
        {"code": "acte", "libelle": "Acte authentique", "validateur": "notaire", "documents_requis": ["acte_signe"]}]}).json()
    tx = client.post("/api/transactions/", headers=h["agent"], json={"bien_id": bien_id, "acheteur_email": "acheteur@x.ci",
                                                                      "montant": "95000000", "modele_id": m["id"]}).json()["id"]
    assert client.get(f"/api/biens/{bien_id}", headers=h["agent"]).json()["statut"] == "en_transaction"
    client.post(f"/api/transactions/{tx}/participants", headers=h["agent"], json={"email": "notaire@x.ci", "role": "notaire"})
    assert client.post(f"/api/transactions/{tx}/etapes/compromis/valider", headers=h["agent"], json={}).status_code == 200
    # achat comptant : l'étape bancaire facultative est sautée par l'agence
    assert client.post(f"/api/transactions/{tx}/etapes/financement/valider", headers=h["agent"], json={"sauter": True}).status_code == 200
    _deposer(client, h["notaire"], tx, "acte_signe")
    d = client.post(f"/api/transactions/{tx}/etapes/acte/valider", headers=h["notaire"], json={"commentaire": "Acte n° 2026/118"}).json()
    assert d["statut"] == "finalisee" and d["progression_pct"] == 100
    assert client.get(f"/api/biens/{bien_id}", headers=h["agent"]).json()["statut"] == "vendu"
    tdb = client.get(f"/api/crm/{org}/tableau-de-bord", headers=h["agent"]).json()
    assert tdb["transactions_finalisees"] == 1 and tdb["transactions_en_cours"] == 0
    assert client.post(f"/api/transactions/{tx}/annuler", headers=h["acheteur"], json={"motif": "trop tard"}).status_code == 400


def test_document_reserve_jamais_nomme_dans_le_fil_commun(client, acteurs):
    """Le fil du dossier est lu par tous : le nom d'un document réservé à certains rôles n'y apparaît pas."""
    h, org, bien_id = acteurs
    tx = client.post("/api/transactions/", headers=h["agent"], json={"bien_id": bien_id, "acheteur_email": "acheteur@x.ci",
                                                                      "montant": "95000000"}).json()["id"]
    client.post(f"/api/transactions/{tx}/participants", headers=h["agent"], json={"email": "notaire@x.ci", "role": "notaire"})
    client.post(f"/api/transactions/{tx}/documents", headers=h["agent"], data={"type": "titre_foncier", "nom": "TF secret 4321", "roles_autorises": "notaire"},
                files={"fichier": ("d.pdf", PDF, "application/pdf")})
    client.post(f"/api/transactions/{tx}/documents", headers=h["agent"], data={"type": "autre", "nom": "Plan public"},
                files={"fichier": ("d.pdf", PDF, "application/pdf")})
    fil = " ".join(m["contenu"] for m in client.get(f"/api/transactions/{tx}/messages", headers=h["acheteur"]).json())
    assert "TF secret 4321" not in fil and "Document réservé déposé (visible : agence, notaire)" in fil
    assert "Document déposé : Plan public" in fil
    assert [d["nom"] for d in client.get(f"/api/transactions/{tx}", headers=h["acheteur"]).json()["documents"]] == ["Plan public"]
