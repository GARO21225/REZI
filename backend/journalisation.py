"""Journaux du serveur : une ligne JSON par événement (lisible par Loki, ELK, `jq`…),
avec un identifiant de requête. Ni mot de passe, ni jeton, ni paramètres d'URL (le jeton
WebSocket y figure) ne sont écrits."""
import json
import logging
import time
import uuid
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware

requete_id: ContextVar[str] = ContextVar("requete_id", default="-")


class FormatJSON(logging.Formatter):
    def format(self, record):
        ligne = {
            "date": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "niveau": record.levelname,
            "source": record.name,
            "message": record.getMessage(),
            "requete": requete_id.get(),
        }
        for cle in ("methode", "chemin", "statut", "duree_ms", "ip"):
            if hasattr(record, cle):
                ligne[cle] = getattr(record, cle)
        if record.exc_info:
            ligne["exception"] = self.formatException(record.exc_info)
        return json.dumps(ligne, ensure_ascii=False)


def configurer(format_json: bool):
    gestionnaire = logging.StreamHandler()
    gestionnaire.setFormatter(FormatJSON() if format_json else
                              logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    racine = logging.getLogger()
    racine.handlers = [gestionnaire]
    racine.setLevel(logging.INFO)
    # Le journal d'accès d'uvicorn contient l'URL complète (jeton WebSocket) : remplacé par le nôtre.
    logging.getLogger("uvicorn.access").disabled = True


acces = logging.getLogger("rezi.acces")


class JournalRequetes(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        jeton = requete_id.set(rid)
        debut = time.perf_counter()
        statut = 500
        try:
            reponse = await call_next(request)
            statut = reponse.status_code
            reponse.headers["X-Request-ID"] = rid
            return reponse
        finally:
            from services.limitation import ip_client
            acces.info("requête", extra={
                "methode": request.method, "chemin": request.url.path, "statut": statut,
                "duree_ms": round((time.perf_counter() - debut) * 1000, 1), "ip": ip_client(request)})
            requete_id.reset(jeton)
