"""
Tests REZI — exécutés sur un vrai PostgreSQL (comme la production), jamais sur SQLite.

Variable : REZI_TEST_PG (URL d'administration, défaut postgresql://postgres:postgres@localhost:5432/postgres).
Chaque session de tests crée ses propres bases jetables (préfixe rezi_test_) et les supprime à la fin.
"""
import os
import sys
import tempfile
import uuid

import pytest
import sqlalchemy as sa

ADMIN_URL = os.getenv("REZI_TEST_PG", "postgresql://postgres:postgres@localhost:5432/postgres")
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

_SUFFIXE = uuid.uuid4().hex[:8]
BASE_APP = f"rezi_test_{_SUFFIXE}"


def url_base(nom: str) -> str:
    return sa.engine.make_url(ADMIN_URL).set(database=nom).render_as_string(hide_password=False)


def creer_base(nom: str):
    eng = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with eng.connect() as c:
        c.execute(sa.text(f'DROP DATABASE IF EXISTS "{nom}"'))
        c.execute(sa.text(f'CREATE DATABASE "{nom}"'))
    eng.dispose()
    return url_base(nom)


def supprimer_base(nom: str):
    eng = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with eng.connect() as c:
        c.execute(sa.text(f'DROP DATABASE IF EXISTS "{nom}" WITH (FORCE)'))
    eng.dispose()


def alembic_upgrade(url: str, cible: str = "head"):
    from alembic import command
    from alembic.config import Config
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "alembic"))
    ancien = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    import config as cfg_mod
    cfg_mod.settings.DATABASE_URL = url
    try:
        command.upgrade(cfg, cible)
    finally:
        os.environ["DATABASE_URL"] = ancien or ""
        cfg_mod.settings.DATABASE_URL = ancien or url


# Environnement de test défini AVANT tout import de l'application
os.environ["DATABASE_URL"] = url_base(BASE_APP)
os.environ["ENV"] = "test"
os.environ["SECRET_KEY"] = uuid.uuid4().hex * 2
os.environ["PAYMENT_MODE"] = "simulation"
os.environ["RESEND_API_KEY"] = ""
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="rezi_uploads_")
os.environ["ALLOW_REGISTER_WITHOUT_OTP"] = "false"


@pytest.fixture(scope="session", autouse=True)
def base_application():
    url = creer_base(BASE_APP)
    alembic_upgrade(url)
    yield url
    from database import engine
    engine.dispose()
    supprimer_base(BASE_APP)


# Tables applicatives (toutes, sauf la version Alembic et les tables internes de PostGIS)


@pytest.fixture(autouse=True)
def base_vide(base_application):
    from database import engine
    with engine.begin() as c:
        tables = [t for (t,) in c.execute(sa.text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
            "AND tablename NOT IN ('alembic_version', 'spatial_ref_sys')"))]
        tables = [t for t in tables if t != "taux_change"] + ["taux_change"]
        c.execute(sa.text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def emails(monkeypatch):
    """Capture les emails au lieu de les envoyer."""
    envoyes = []

    async def faux_envoi(to, subject, html):
        envoyes.append({"to": to, "subject": subject, "html": html})
        return True

    import services.email_service as es
    monkeypatch.setattr(es, "envoyer_email", faux_envoi)
    return envoyes


@pytest.fixture
def client():
    """Client de test ouvert en contexte : requêtes et WebSocket partagent UNE boucle d'événements,
    comme sur le vrai serveur (sinon deux WebSocket ne peuvent pas s'envoyer de messages)."""
    from fastapi.testclient import TestClient
    import main
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def settings():
    from config import settings as s
    return s


def creer_utilisateur(email="a@rezi.ci", mdp="motdepasse", role="usager", prenom="Awa", nom="Kone"):
    from database import SessionLocal
    from models.user import User
    from routers.auth import hash_password, create_token
    db = SessionLocal()
    u = User(email=email, hashed_password=hash_password(mdp), nom=nom, prenom=prenom, role=role, is_active=True)
    db.add(u)
    db.commit()
    db.refresh(u)
    jeton = create_token({"sub": str(u.id), "role": role})
    uid = u.id
    db.close()
    return uid, {"Authorization": f"Bearer {jeton}"}


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def creer_residence(client, entetes, titre="Studio Cocody", prix=10000):
    r = client.post("/api/residences/", headers=entetes, data=dict(
        titre=titre, adresse="Cocody", latitude="5.35", longitude="-3.98",
        type_logement="studio", prix_par_nuit=str(prix), capacite="2"),
        files={"photo_facade": ("facade.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    return r.json()["id"]
