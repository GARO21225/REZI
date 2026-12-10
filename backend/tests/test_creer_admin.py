"""Outil de création du premier administrateur (base de production vide, inscription par e-mail indisponible)."""
import builtins
import getpass

from conftest import creer_utilisateur


def _saisies(monkeypatch, reponses, mots_de_passe):
    r, m = iter(reponses), iter(mots_de_passe)
    monkeypatch.setattr(builtins, "input", lambda _q="": next(r))
    monkeypatch.setattr(getpass, "getpass", lambda _q="": next(m))


def test_creation_puis_connexion(client, monkeypatch, capsys):
    import creer_admin
    _saisies(monkeypatch, ["Admin@Rezi.CI", "Edgar", "Kouamé", ""], ["court", "motdepasse-solide", "motdepasse-solide"])
    creer_admin.main()
    assert "Compte administrateur créé : admin@rezi.ci" in capsys.readouterr().out
    r = client.post("/api/auth/login", data={"username": "admin@rezi.ci", "password": "motdepasse-solide"})
    assert r.status_code == 200, r.text
    moi = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert moi["role"] == "admin"
    from database import SessionLocal
    from models.audit import JournalAudit
    db = SessionLocal()
    assert db.query(JournalAudit).filter(JournalAudit.action == "admin.cree_en_ligne_de_commande").count() == 1
    db.close()


def test_promotion_d_un_compte_existant_sans_changer_son_mot_de_passe(client, monkeypatch):
    import creer_admin
    creer_utilisateur(email="awa@rezi.ci", mdp="ancienmotdepasse")
    _saisies(monkeypatch, ["awa@rezi.ci", "oui", "non"], [])
    creer_admin.main()
    r = client.post("/api/auth/login", data={"username": "awa@rezi.ci", "password": "ancienmotdepasse"})
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()["role"] == "admin"


def test_refus_de_promotion_ne_change_rien(client, monkeypatch):
    import pytest
    import creer_admin
    creer_utilisateur(email="awa@rezi.ci")
    _saisies(monkeypatch, ["awa@rezi.ci", "non"], [])
    with pytest.raises(SystemExit):
        creer_admin.main()
    from database import SessionLocal
    from models.user import User
    db = SessionLocal()
    assert db.query(User).filter(User.email == "awa@rezi.ci").one().role == "usager"
    db.close()
