import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from config import settings, verifier_configuration, ConfigurationInvalide
from routers import auth, residences, users, reservations, paiements, messages, notifications, admin, devises, pieces, appli, appels
from services import planificateur

import journalisation
journalisation.configurer(settings.LOG_JSON)

# Le schéma de la base est géré UNIQUEMENT par Alembic (`alembic upgrade head`, lancé au
# démarrage du conteneur). `Base.metadata.create_all` n'est plus appelé : il masquait les
# migrations manquantes (voir docs/audit/REZI_AUDIT_TECHNIQUE.md § 3.2).

_erreurs = verifier_configuration(settings)
if _erreurs:
    raise ConfigurationInvalide("Configuration refusée :\n- " + "\n- ".join(_erreurs))

@asynccontextmanager
async def cycle_de_vie(_app):
    planificateur.demarrer()
    yield
    await planificateur.arreter()


app = FastAPI(
    lifespan=cycle_de_vie,
    title="REZI API",
    description="API de réservation géolocalisée — Côte d'Ivoire",
    version="1.1.0",
    docs_url="/docs" if settings.DOCS_ENABLED else None,
    redoc_url="/redoc" if settings.DOCS_ENABLED else None,
    openapi_url="/openapi.json" if settings.DOCS_ENABLED else None,
)

# Le jeton voyage dans l'en-tête Authorization : aucune requête « avec identifiants »
# (cookies) n'est autorisée depuis une autre origine.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class EnTetesFichiers(BaseHTTPMiddleware):
    """Les fichiers téléversés ne doivent jamais être interprétés autrement que leur type déclaré."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/uploads/"):
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; sandbox"
        return response


class ParametresAJour(BaseHTTPMiddleware):
    """Réglages de l'administration (Paramètres) relus au plus toutes les 30 s, sans redémarrage."""
    async def dispatch(self, request, call_next):
        from starlette.concurrency import run_in_threadpool
        from services.parametres import rafraichir_si_besoin
        await run_in_threadpool(rafraichir_si_besoin)
        return await call_next(request)


app.add_middleware(ParametresAJour)
app.add_middleware(EnTetesFichiers)
app.add_middleware(journalisation.JournalRequetes)

# Fichiers téléversés (photos publiques des annonces)
# Seul le dossier des photos est public. uploads/prive (documents des biens, des transactions)
# n'est servi que par les routes qui vérifient les droits ; uploads/documents n'est plus exposé.
os.makedirs(os.path.join(settings.UPLOAD_DIR, "photos"), exist_ok=True)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "prive"), exist_ok=True)
app.mount("/uploads/photos", StaticFiles(directory=os.path.join(settings.UPLOAD_DIR, "photos")), name="photos")

app.include_router(auth.router, prefix="/api/auth", tags=["Authentification"])
app.include_router(users.router, prefix="/api/users", tags=["Utilisateurs"])
app.include_router(users.router_favoris, prefix="/api/favoris", tags=["Utilisateurs"])
app.include_router(residences.router, prefix="/api/residences", tags=["Résidences"])
app.include_router(reservations.router, prefix="/api/reservations", tags=["Réservations"])
app.include_router(paiements.router, prefix="/api/paiements", tags=["Paiements Mobile Money"])
app.include_router(messages.router, prefix="/api/messages", tags=["Messagerie"])
app.include_router(notifications.router, prefix="/api/notifications", tags=["Notifications Push"])
app.include_router(pieces.router, prefix="/api/users", tags=["Pièces d'identité"])
app.include_router(pieces.router_admin, prefix="/api/admin/pieces", tags=["Pièces d'identité"])
app.include_router(admin.router, prefix="/api/admin", tags=["Administration"])
app.include_router(devises.router, prefix="/api/devises", tags=["Devises"])
app.include_router(appli.router, prefix="/api/appli", tags=["Application mobile"])
app.include_router(appels.router, prefix="/api/appels", tags=["Appels audio / vidéo"])

# ── Modules métier (monolithe modulaire, voir docs/ARCHITECTURE.md) ──
from modules.organisations.routes import router as organisations_router  # noqa: E402
from modules.biens.routes import router as biens_router  # noqa: E402
from modules.crm.routes import router as crm_router  # noqa: E402
from modules.transactions.routes import router as transactions_router  # noqa: E402
from modules.patrimoine.routes import router as patrimoine_router  # noqa: E402
from modules.location.routes import router as location_router  # noqa: E402
from modules.sig.routes import router as sig_router  # noqa: E402
from modules.facturation.routes import router as facturation_router  # noqa: E402

app.include_router(organisations_router, prefix="/api/organisations", tags=["Organisations"])
app.include_router(biens_router, prefix="/api/biens", tags=["Biens"])
app.include_router(crm_router, prefix="/api/crm", tags=["CRM"])
app.include_router(transactions_router, prefix="/api/transactions", tags=["Transactions"])
app.include_router(patrimoine_router, prefix="/api/patrimoine", tags=["Jumeau numérique"])
app.include_router(location_router, prefix="/api/location", tags=["Gestion locative"])
app.include_router(sig_router, prefix="/api/sig", tags=["SIG"])
app.include_router(facturation_router, prefix="/api/factures", tags=["Factures"])


@app.get("/")
def root():
    return {"message": "Bienvenue sur REZI API", "version": "1.1.0"}


@app.get("/health")
def health():
    """Vivacité : le processus répond."""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Disponibilité : base joignable et schéma à jour (dernière migration appliquée)."""
    from fastapi.responses import JSONResponse
    from sqlalchemy import text
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from database import engine
    try:
        with engine.connect() as c:
            version = c.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception as e:
        return JSONResponse({"status": "indisponible", "base": f"erreur ({type(e).__name__})"}, status_code=503)
    base = os.path.dirname(os.path.abspath(__file__))
    cfg = Config(os.path.join(base, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(base, "alembic"))
    attendue = ScriptDirectory.from_config(cfg).get_current_head()
    if version != attendue:
        return JSONResponse({"status": "indisponible", "migration": version, "attendue": attendue}, status_code=503)
    return {"status": "ok", "migration": version}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
