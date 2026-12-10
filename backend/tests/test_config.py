import pytest

from config import Settings, verifier_configuration


@pytest.fixture
def env(monkeypatch):
    for k in ("SECRET_KEY", "PAYMENT_MODE", "ALLOW_REGISTER_WITHOUT_OTP", "DOCS_ENABLED"):
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


def test_production_refuse_cle_absente_ou_publique(env):
    env.setenv("ENV", "production")
    assert verifier_configuration(Settings())
    env.setenv("SECRET_KEY", "rezi-super-secret-key-changez-en-prod")
    assert verifier_configuration(Settings())
    env.setenv("SECRET_KEY", "a" * 64)
    assert verifier_configuration(Settings()) == []


def test_production_refuse_paiement_simule(env):
    env.setenv("ENV", "production")
    env.setenv("SECRET_KEY", "a" * 64)
    env.setenv("PAYMENT_MODE", "simulation")
    assert any("simulation" in e for e in verifier_configuration(Settings()))


def test_valeurs_par_defaut_production(env):
    env.setenv("ENV", "production")
    s = Settings()
    assert s.PAYMENT_MODE == "disabled"
    assert s.ALLOW_REGISTER_WITHOUT_OTP is False
    assert s.DOCS_ENABLED is False


def test_aucune_cle_resend_dans_le_code():
    import os, re
    racine = os.path.dirname(os.path.dirname(__file__))
    for dossier, _, fichiers in os.walk(racine):
        if "tests" in dossier or "__pycache__" in dossier:
            continue
        for f in fichiers:
            if f.endswith(".py"):
                # Clé Resend : « re_ » en début de mot, puis des blocs aléatoires mêlant chiffres et majuscules
                motif = r"\bre_(?=[A-Za-z0-9_]*\d)(?=[A-Za-z0-9_]*[A-Z])[A-Za-z0-9]{6,}_[A-Za-z0-9]{6,}"
                assert not re.search(motif, open(os.path.join(dossier, f), encoding="utf-8").read()), f


def test_cors_sans_identifiants(client):
    r = client.options("/api/auth/me", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-credentials") != "true"
