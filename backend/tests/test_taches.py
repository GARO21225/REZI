"""Tâches de fond : Celery + Valkey (conteneur « taches »)."""
import threading
from datetime import date, timedelta

from conftest import creer_utilisateur


def test_configuration_celery():
    import taches
    from config import settings
    planif = taches.app.conf.beat_schedule["passage-planifie"]
    assert planif["task"] == "rezi.passage_planifie"
    assert planif["schedule"] == float(settings.PLANIFICATEUR_INTERVALLE)
    assert taches.app.conf.task_acks_late is True          # une tâche interrompue est reprise
    assert "rezi.passage_planifie" in taches.app.tasks


def test_la_tache_fait_le_passage_et_notifie_depuis_un_processus_sans_boucle(client, monkeypatch):
    """Le worker Celery n'a ni boucle asyncio ni WebSocket : la notification est enregistrée
    et le push part quand même (asyncio.run), sans erreur."""
    import taches
    from routers import messages
    _, h = creer_utilisateur(email="agent@agence.ci")
    org = client.post("/api/organisations/", headers=h, json={"nom": "Agence", "type": "agence"}).json()["id"]
    cid = client.post(f"/api/crm/{org}/clients", headers=h, json={"nom": "Traoré", "telephone": "0102"}).json()["id"]
    client.post(f"/api/crm/{org}/relances", headers=h, json={
        "titre": "Rappeler", "client_id": cid, "echeance": (date.today() - timedelta(days=1)).isoformat() + "T08:00:00Z"})
    envois = []

    async def capter(uid, payload):
        envois.append(payload["titre"])
    monkeypatch.setattr(messages.manager, "send_to_user", capter)
    resultat = []
    t = threading.Thread(target=lambda: resultat.append(taches.passage_planifie.apply().get()))   # comme dans le worker
    t.start()
    t.join(30)
    assert resultat == [{"loyers en retard": 0, "relances CRM": 1, "calendriers iCal": 0}]
    assert envois == ["Relance à faire"]
    assert client.get("/api/notifications/", headers=h).json()["notifications"][0]["titre"] == "Relance à faire"


def test_l_api_laisse_les_taches_a_celery_quand_valkey_est_configure(monkeypatch):
    import asyncio
    from config import settings
    from services import planificateur
    monkeypatch.setattr(settings, "CELERY_BROKER_URL", "redis://valkey:6379/0")
    monkeypatch.setattr(settings, "PLANIFICATEUR_ACTIF", True)

    async def essai():
        planificateur.demarrer()
        return planificateur._tache
    assert asyncio.run(essai()) is None


def test_le_registre_charge_tous_les_modeles_connus_d_alembic():
    """Le worker charge les mêmes modèles qu'alembic/env.py (sinon : NoReferencedTableError en production)."""
    import os
    import re
    import registre_modeles
    charges = set(registre_modeles.charger())
    env = open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "alembic", "env.py"), encoding="utf-8").read()
    attendus = {f"modules.{m}.models" for m in re.findall(r"from modules\.(\w+) import models", env)}
    attendus |= {f"models.{m.strip()}" for m in re.search(r"from models import ([\w, ]+)", env).group(1).split(",")}
    assert attendus <= charges, attendus - charges


def test_le_verrou_est_toujours_rendu_meme_quand_la_session_change_de_connexion(client):
    """Régression : le verrou était pris sur une connexion et rendu sur une autre (après un commit,
    la session repart du pool) ; il restait détenu à vie et plus aucun rappel ne partait."""
    from sqlalchemy import text
    from database import SessionLocal, engine
    from services import planificateur
    occupees = [engine.connect() for _ in range(3)]      # plusieurs connexions dans le pool
    [c.close() for c in occupees]
    for _ in range(3):
        planificateur.executer_une_fois()
    db = SessionLocal()
    restants = db.execute(text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND objid = :v"),
                          {"v": planificateur.VERROU}).scalar()
    db.close()
    assert restants == 0
    assert planificateur.executer_une_fois() != {}        # un nouveau passage n'est pas bloqué


def test_battement_de_supervision(monkeypatch):
    """Après chaque passage : « up » si tout va bien, « down » + nom de la tâche en échec ; une
    supervision injoignable ne fait jamais échouer la tâche."""
    import httpx
    import taches
    from config import settings
    appels = []
    monkeypatch.setattr(httpx, "get", lambda url, params=None, timeout=None: appels.append((url, params)))
    monkeypatch.setattr(settings, "SUPERVISION_PUSH_URL", "http://supervision:3001/api/push/abc")
    taches.signaler_a_la_supervision({"loyers en retard": 0, "relances CRM": 2})
    taches.signaler_a_la_supervision({"loyers en retard": None, "relances CRM": 0})
    taches.signaler_a_la_supervision({})                     # passage fait ailleurs : rien
    assert appels == [("http://supervision:3001/api/push/abc", {"status": "up", "msg": "OK"}),
                      ("http://supervision:3001/api/push/abc", {"status": "down", "msg": "échec : loyers en retard"})]

    def panne(*a, **k):
        raise httpx.ConnectError("injoignable")
    monkeypatch.setattr(httpx, "get", panne)
    taches.signaler_a_la_supervision({"loyers en retard": 0})   # ne lève rien
    monkeypatch.setattr(settings, "SUPERVISION_PUSH_URL", "")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: appels.append("ne doit pas être appelé"))
    taches.signaler_a_la_supervision({"loyers en retard": 0})
    assert "ne doit pas être appelé" not in appels
