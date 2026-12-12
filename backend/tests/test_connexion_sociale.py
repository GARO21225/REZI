"""Connexion avec Google / Apple : jetons vérifiés avec les clés publiques du fournisseur (ici, des clés de test)."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from conftest import creer_utilisateur

CLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
AUTRE_CLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jeton(cle=CLE, **champs):
    base = {"iss": "https://accounts.google.com", "aud": "web-client.apps.googleusercontent.com", "sub": "123",
            "email": "awa@gmail.com", "email_verified": True, "given_name": "Awa", "family_name": "Koné",
            "iat": int(time.time()), "exp": int(time.time()) + 600}
    base.update(champs)
    return jwt.encode(base, cle, algorithm="RS256")


@pytest.fixture
def fournisseurs(monkeypatch, settings):
    from services import connexion_sociale
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_IDS", ["web-client.apps.googleusercontent.com", "android-client"])
    monkeypatch.setattr(settings, "APPLE_CLIENT_IDS", ["ci.rezi.web"])
    monkeypatch.setattr(connexion_sociale, "_cle_publique", lambda f, j: CLE.public_key())


def test_boutons_masques_tant_que_rien_n_est_configure(client):
    assert client.get("/api/auth/fournisseurs").json() == {"google": None, "apple": None}
    assert client.post("/api/auth/google", data={"id_token": "x"}).status_code == 503


def test_google_cree_puis_reconnait_le_compte(client, fournisseurs):
    assert client.get("/api/auth/fournisseurs").json() == {"google": "web-client.apps.googleusercontent.com", "apple": "ci.rezi.web"}
    r = client.post("/api/auth/google", data={"id_token": _jeton()})
    assert r.status_code == 200 and r.json()["user"]["prenom"] == "Awa" and r.json()["user"]["nom"] == "Koné"
    jeton_rezi = r.json()["access_token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {jeton_rezi}"}).json()["email"] == "awa@gmail.com"
    # même personne, autre appareil (identifiant Android) : même compte
    r2 = client.post("/api/auth/google", data={"id_token": _jeton(aud="android-client")})
    assert r2.json()["user"]["id"] == r.json()["user"]["id"]


def test_compte_existant_par_email_est_rattache(client, fournisseurs):
    uid, _ = creer_utilisateur(email="awa@gmail.com")
    assert client.post("/api/auth/google", data={"id_token": _jeton()}).json()["user"]["id"] == uid


@pytest.mark.parametrize("champs, attendu", [
    ({"aud": "client-d-un-autre-site"}, 401),            # jeton émis pour une autre application
    ({"iss": "https://pirate.example"}, 401),
    ({"exp": int(time.time()) - 3600}, 401),             # expiré
    ({"email_verified": False}, 401),                    # email non vérifié : pas de prise de compte
    ({"email": None}, 400),
])
def test_jetons_refuses(client, fournisseurs, champs, attendu):
    assert client.post("/api/auth/google", data={"id_token": _jeton(**champs)}).status_code == attendu


def test_signature_falsifiee_refusee(client, fournisseurs):
    assert client.post("/api/auth/google", data={"id_token": _jeton(cle=AUTRE_CLE)}).status_code == 401


def test_apple_avec_nom_transmis_a_la_premiere_connexion(client, fournisseurs):
    j = _jeton(iss="https://appleid.apple.com", aud="ci.rezi.web", email="x@privaterelay.appleid.com",
               email_verified="true", given_name=None, family_name=None)
    r = client.post("/api/auth/apple", data={"id_token": j, "prenom": "Yao", "nom": "Kouassi"})
    assert r.status_code == 200 and r.json()["user"]["prenom"] == "Yao"
    assert client.post("/api/auth/apple", data={"id_token": _jeton()}).status_code == 401   # jeton Google refusé côté Apple


def test_compte_desactive_refuse(client, fournisseurs):
    from database import SessionLocal
    from models.user import User
    uid, _ = creer_utilisateur(email="awa@gmail.com")
    db = SessionLocal(); u = db.query(User).get(uid); u.is_active = False; db.commit(); db.close()
    assert client.post("/api/auth/google", data={"id_token": _jeton()}).status_code == 403
