import re

from conftest import creer_utilisateur


def _dernier_code(emails):
    return re.search(r">(\d{6})<", emails[-1]["html"]).group(1)


def test_profil_sans_hash_ni_jeton(client):
    _, h = creer_utilisateur()
    for chemin in ("/api/users/me", "/api/auth/me"):
        corps = client.get(chemin, headers=h).json()
        assert corps["email"] == "a@rezi.ci"
        for interdit in ("hashed_password", "fcm_token", "carte_identite_url", "justificatif_domicile_url"):
            assert interdit not in corps, (chemin, interdit)


def test_inscription_directe_refusee_hors_developpement(client):
    r = client.post("/api/auth/register", data=dict(email="x@rezi.ci", mot_de_passe="secret12", nom="X", prenom="Y"))
    assert r.status_code == 403


def test_inscription_avec_code(client, emails):
    r = client.post("/api/auth/register/request-otp", data=dict(email="New@Rezi.ci", mot_de_passe="secret12", nom="N", prenom="Ama"))
    assert r.status_code == 200, r.text
    code = _dernier_code(emails)
    # le mot de passe n'est jamais stocké en clair
    from database import SessionLocal
    from models.verification import CodeVerification
    db = SessionLocal()
    enreg = db.query(CodeVerification).one()
    assert "secret12" not in str(enreg.donnees) and code not in enreg.code_hash
    db.close()
    r = client.post("/api/auth/register/verify-otp", data=dict(email="new@rezi.ci", code=code))
    assert r.status_code == 200, r.text
    assert client.post("/api/auth/login", data=dict(username="new@rezi.ci", password="secret12")).status_code == 200
    # code à usage unique
    assert client.post("/api/auth/register/verify-otp", data=dict(email="new@rezi.ci", code=code)).status_code == 400


def test_code_bloque_apres_5_essais(client, emails):
    client.post("/api/auth/register/request-otp", data=dict(email="b@rezi.ci", mot_de_passe="secret12", nom="N", prenom="P"))
    bon = _dernier_code(emails)
    faux = "000000" if bon != "000000" else "111111"
    statuts = [client.post("/api/auth/register/verify-otp", data=dict(email="b@rezi.ci", code=faux)).status_code for _ in range(5)]
    assert statuts[:4] == [400] * 4 and statuts[4] == 429
    # même le bon code ne marche plus
    assert client.post("/api/auth/register/verify-otp", data=dict(email="b@rezi.ci", code=bon)).status_code == 400


def test_echec_envoi_email_signale(client):
    # RESEND_API_KEY vide : l'email ne part pas, l'API le dit au lieu d'attendre un code qui n'arrivera jamais
    r = client.post("/api/auth/register/request-otp", data=dict(email="c@rezi.ci", mot_de_passe="secret12", nom="N", prenom="P"))
    assert r.status_code == 503


def test_mot_de_passe_oublie_ne_change_rien_sans_code(client, emails):
    creer_utilisateur(email="v@rezi.ci", mdp="ancienmdp")
    r = client.post("/api/auth/forgot-password", json={"email": "v@rezi.ci"})
    assert r.status_code == 200
    # le mot de passe actuel fonctionne toujours
    assert client.post("/api/auth/login", data=dict(username="v@rezi.ci", password="ancienmdp")).status_code == 200
    code = _dernier_code(emails)
    assert client.post("/api/auth/reset-password", json={"email": "v@rezi.ci", "code": "999999" if code != "999999" else "888888",
                                                         "nouveau_mot_de_passe": "nouveaumdp"}).status_code == 400
    r = client.post("/api/auth/reset-password", json={"email": "v@rezi.ci", "code": code, "nouveau_mot_de_passe": "nouveaumdp"})
    assert r.status_code == 200, r.text
    assert client.post("/api/auth/login", data=dict(username="v@rezi.ci", password="nouveaumdp")).status_code == 200
    assert client.post("/api/auth/login", data=dict(username="v@rezi.ci", password="ancienmdp")).status_code == 401


def test_mot_de_passe_oublie_meme_reponse_compte_inconnu(client, emails):
    creer_utilisateur(email="v@rezi.ci")
    a = client.post("/api/auth/forgot-password", json={"email": "v@rezi.ci"}).json()
    b = client.post("/api/auth/forgot-password", json={"email": "inconnu@rezi.ci"}).json()
    assert a == b and len(emails) == 1


def test_changement_mot_de_passe_json_et_formulaire(client):
    _, h = creer_utilisateur(mdp="motdepasse")
    r = client.post("/api/auth/change-password", headers=h, json={"ancien_mot_de_passe": "motdepasse", "nouveau_mot_de_passe": "deuxieme"})
    assert r.status_code == 200
    h = {"Authorization": "Bearer " + r.json()["access_token"]}  # nouveau jeton (l'ancien est révoqué)
    assert client.post("/api/auth/change-password", headers=h, data={"ancien_mot_de_passe": "deuxieme", "nouveau_mot_de_passe": "troisieme"}).status_code == 200


def test_connexion_sociale_exige_email_verifie(client, monkeypatch):
    import routers.auth as auth
    creer_utilisateur(email="victime@rezi.ci")
    monkeypatch.setattr(auth, "_verifier_jeton_firebase", lambda t: {
        "email": "victime@rezi.ci", "email_verified": False, "firebase": {"sign_in_provider": "password"}})
    assert client.post("/api/auth/social-login", data={"id_token": "x"}).status_code == 401
    monkeypatch.setattr(auth, "_verifier_jeton_firebase", lambda t: {
        "email": "victime@rezi.ci", "email_verified": True, "firebase": {"sign_in_provider": "password"}})
    assert client.post("/api/auth/social-login", data={"id_token": "x"}).status_code == 401
    monkeypatch.setattr(auth, "_verifier_jeton_firebase", lambda t: {
        "email": "nouveau@gmail.com", "email_verified": True, "name": "Kofi Yao", "firebase": {"sign_in_provider": "google.com"}})
    r = client.post("/api/auth/social-login", data={"id_token": "x"})
    assert r.status_code == 200 and r.json()["user"]["prenom"] == "Kofi"


def test_jeton_signe_avec_ancienne_cle_publique_refuse(client):
    import jwt
    uid, _ = creer_utilisateur()
    faux = jwt.encode({"sub": str(uid), "role": "admin"}, "rezi-super-secret-key-changez-en-prod", "HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {faux}"}).status_code == 401


def test_email_par_smtp_sans_domaine(client, settings, monkeypatch):
    """Sans Resend, les codes d'inscription partent par SMTP (Gmail, Brevo…) ; sans rien : 503 explicite."""
    import services.email_service as es
    for k in ("RESEND_API_KEY", "RESEND_FROM", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
        monkeypatch.setattr(settings, k, "")
    corps = dict(email="smtp@rezi.ci", mot_de_passe="motdepasse-solide", nom="Kone", prenom="Awa")
    r = client.post("/api/auth/register/request-otp", data=corps)
    assert r.status_code == 503 and "code" in r.json()["detail"]
    envoyes = []
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setattr(settings, "SMTP_USER", "rezi.test@gmail.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "mot-de-passe-application")
    monkeypatch.setattr(es, "_envoyer_smtp", lambda to, sujet, html: envoyes.append((to, sujet, html)))
    assert es.moyen_email() == "smtp"
    r = client.post("/api/auth/register/request-otp", data={**corps, "email": "smtp2@rezi.ci"})
    assert r.status_code == 200, r.text
    assert envoyes and envoyes[0][0] == "smtp2@rezi.ci"
