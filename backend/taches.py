"""
Tâches de fond de REZI : Celery (BSD-3) avec Valkey (BSD-3) comme file de messages.

Lancement (conteneur « taches » de docker-compose) :
    celery -A taches worker -B --loglevel=INFO --concurrency=2

- `-B` lance aussi l'ordonnanceur (beat) dans le même conteneur : un seul conteneur suffit
  sur un VPS. Le passage périodique est de toute façon protégé par un verrou PostgreSQL
  (services/planificateur.py) : deux ordonnanceurs ne feraient jamais le travail en double.
- Sans CELERY_BROKER_URL (développement, tests), l'API garde sa boucle interne : rien ne
  change pour qui n'a pas Valkey.

Tâche : rezi.passage_planifie — rappels de loyers en retard et relances CRM échues
(services/planificateur.py). Toute nouvelle tâche de fond s'ajoute ici.
"""
import logging
import os
import sys

# « celery -A taches » ajoute le dossier courant au chemin Python le temps de charger ce module,
# puis l'en RETIRE : les imports faits ensuite dans les tâches (services, modules…) échouaient
# dans les processus du worker (ModuleNotFoundError). Le dossier est remis à chaque exécution.
_ICI = os.path.dirname(os.path.abspath(__file__))


def _chemin_backend():
    if _ICI not in sys.path:
        sys.path.insert(0, _ICI)


_chemin_backend()
from celery import Celery  # noqa: E402

from config import settings  # noqa: E402

logger = logging.getLogger("rezi.taches")

app = Celery("rezi", broker=settings.CELERY_BROKER_URL or "memory://")
app.conf.update(
    task_ignore_result=True,            # aucun résultat stocké : Valkey ne sert que de file
    task_acks_late=True,                # une tâche interrompue (redémarrage) est reprise
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    broker_connection_retry_on_startup=True,
    timezone="Africa/Abidjan",
    enable_utc=True,
    worker_hijack_root_logger=False,
    beat_schedule={
        "passage-planifie": {"task": "rezi.passage_planifie", "schedule": float(settings.PLANIFICATEUR_INTERVALLE)},
        # infrastructures OSM : vérifié toutes les heures, téléchargé seulement si absent ou vieux d'un mois
        "infrastructures": {"task": "rezi.infrastructures", "schedule": 3600.0},
    },
)


@app.task(name="rezi.passage_planifie")
def passage_planifie() -> dict:
    _chemin_backend()
    import registre_modeles
    registre_modeles.charger()
    from services.planificateur import executer_une_fois
    resultats = executer_une_fois()
    signaler_a_la_supervision(resultats)
    return resultats


def signaler_a_la_supervision(resultats: dict):
    """Battement « tout va bien » pour Uptime Kuma ; une tâche en échec (None) envoie « down »."""
    url = settings.SUPERVISION_PUSH_URL
    if not url or resultats == {}:          # {} : passage fait par un autre processus, rien à signaler
        return
    import httpx
    echecs = [nom for nom, v in resultats.items() if v is None]
    try:
        httpx.get(url, params={"status": "down" if echecs else "up",
                               "msg": ("échec : " + ", ".join(echecs)) if echecs else "OK"}, timeout=5)
    except Exception as e:      # la supervision ne doit jamais faire échouer la tâche
        logger.warning("Supervision injoignable : %s", type(e).__name__)


@app.task(name="rezi.infrastructures", soft_time_limit=1800)
def infrastructures() -> dict:
    _chemin_backend()
    import registre_modeles
    registre_modeles.charger()
    from services.planificateur import infrastructures_si_besoin
    return infrastructures_si_besoin()


from celery.signals import task_prerun, worker_ready  # noqa: E402


@task_prerun.connect
def _parametres_a_jour(**_):
    """Réglages saisis dans Administration → Paramètres (e-mails, paiement) relus avant chaque tâche."""
    from services.parametres import rafraichir_si_besoin
    rafraichir_si_besoin()


@worker_ready.connect
def _au_demarrage(sender=None, **_):
    """Dès le démarrage du conteneur : carte des infrastructures remplie sans attendre une heure."""
    infrastructures.delay()
