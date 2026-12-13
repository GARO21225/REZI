"""Administration → Paramètres : réglages saisis dans l'application, prioritaires sur .env."""
from conftest import creer_utilisateur


def _admin():
    return creer_utilisateur(email="admin-param@rezi.ci", role="admin")[1]


def test_reserve_aux_administrateurs(client):
    _, usager = creer_utilisateur(email="u-param@rezi.ci")
    assert client.get("/api/admin/parametres", headers=usager).status_code == 403
    assert client.put("/api/admin/parametres", headers=usager, json={"valeurs": {"SMTP_HOST": "x"}}).status_code == 403


def test_secret_chiffre_jamais_renvoye_et_applique(client, settings, monkeypatch):
    from services import parametres as P
    monkeypatch.setitem(P.ORIGINAUX, "SMTP_HOST", "")
    monkeypatch.setitem(P.ORIGINAUX, "SMTP_PASSWORD", "")
    h = _admin()
    r = client.put("/api/admin/parametres", headers=h, json={"valeurs": {
        "SMTP_HOST": "smtp.gmail.com", "SMTP_USER": "rezi.ci@gmail.com", "SMTP_PASSWORD": "abcdefghijklmnop", "SMTP_PORT": "587"}})
    assert r.status_code == 200, r.text
    # appliqué tout de suite, sans redémarrage
    assert settings.SMTP_HOST == "smtp.gmail.com" and settings.SMTP_PASSWORD == "abcdefghijklmnop" and settings.SMTP_PORT == 587
    from services.email_service import moyen_email
    assert moyen_email() == "smtp"
    # jamais renvoyé : seulement « défini » et les 4 derniers caractères
    lst = {p["cle"]: p for p in client.get("/api/admin/parametres", headers=h).json()["parametres"]}
    assert "valeur" not in lst["SMTP_PASSWORD"] and lst["SMTP_PASSWORD"]["apercu"] == "••••mnop"
    assert lst["SMTP_PASSWORD"]["source"] == "parametres" and lst["SMTP_HOST"]["valeur"] == "smtp.gmail.com"
    # chiffré en base
    from database import SessionLocal
    from models.parametre import Parametre
    db = SessionLocal()
    brut = db.get(Parametre, "SMTP_PASSWORD").valeur
    db.close()
    assert "abcdefghijklmnop" not in brut and P.dechiffrer(brut) == "abcdefghijklmnop"
    # secret laissé vide : inchangé
    client.put("/api/admin/parametres", headers=h, json={"valeurs": {"SMTP_PASSWORD": ""}})
    assert settings.SMTP_PASSWORD == "abcdefghijklmnop"
    # effacer : retour à la valeur de .env (vide ici)
    client.put("/api/admin/parametres", headers=h, json={"effacer": ["SMTP_PASSWORD", "SMTP_HOST", "SMTP_USER", "SMTP_PORT"]})
    assert settings.SMTP_PASSWORD == "" and moyen_email() == "aucun"


def test_valeurs_invalides_refusees_sans_rien_enregistrer(client, settings):
    h = _admin()
    r = client.put("/api/admin/parametres", headers=h, json={"valeurs": {
        "SMTP_PORT": "abc", "PAYMENT_MODE": "nimporte", "APP_URL": "rezi.ci", "SMTP_HOST": "smtp.ok.ci"}})
    assert r.status_code == 400
    lst = {p["cle"]: p for p in client.get("/api/admin/parametres", headers=h).json()["parametres"]}
    assert lst["SMTP_HOST"]["source"] != "parametres"      # rien n'a été enregistré
    assert client.put("/api/admin/parametres", headers=h, json={"valeurs": {"INCONNU": "x"}}).status_code == 400
    assert client.put("/api/admin/parametres", headers=h, json={"valeurs": {"SECRET_KEY": "x"}}).status_code == 400


def test_liste_et_frais_agregateur(client, settings):
    h = _admin()
    client.put("/api/admin/parametres", headers=h, json={"valeurs": {"GOOGLE_CLIENT_IDS": "a.apps.googleusercontent.com, b.apps", "CINETPAY_FRAIS_CLIENT": "0,03"}})
    assert settings.GOOGLE_CLIENT_IDS == ["a.apps.googleusercontent.com", "b.apps"]
    from services.mobile_money import taux_frais
    assert taux_frais("cinetpay") == 0.03
    client.put("/api/admin/parametres", headers=h, json={"effacer": ["GOOGLE_CLIENT_IDS", "CINETPAY_FRAIS_CLIENT"]})
