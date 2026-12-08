import logging
import os

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from config import settings, verifier_configuration, ConfigurationInvalide
from routers import auth, residences, users, reservations, paiements, messages, notifications, admin, devises

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")

# Le schéma de la base est géré UNIQUEMENT par Alembic (`alembic upgrade head`, lancé au
# démarrage du conteneur). `Base.metadata.create_all` n'est plus appelé : il masquait les
# migrations manquantes (voir docs/audit/REZI_AUDIT_TECHNIQUE.md § 3.2).

_erreurs = verifier_configuration(settings)
if _erreurs:
    raise ConfigurationInvalide("Configuration refusée :\n- " + "\n- ".join(_erreurs))

app = FastAPI(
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


app.add_middleware(EnTetesFichiers)

# Fichiers téléversés (photos publiques des annonces)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "photos"), exist_ok=True)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "documents"), exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

app.include_router(auth.router, prefix="/api/auth", tags=["Authentification"])
app.include_router(users.router, prefix="/api/users", tags=["Utilisateurs"])
app.include_router(users.router_favoris, prefix="/api/favoris", tags=["Utilisateurs"])
app.include_router(residences.router, prefix="/api/residences", tags=["Résidences"])
app.include_router(reservations.router, prefix="/api/reservations", tags=["Réservations"])
app.include_router(paiements.router, prefix="/api/paiements", tags=["Paiements Mobile Money"])
app.include_router(messages.router, prefix="/api/messages", tags=["Messagerie"])
app.include_router(notifications.router, prefix="/api/notifications", tags=["Notifications Push"])
app.include_router(admin.router, prefix="/api/admin", tags=["Administration"])
app.include_router(devises.router, prefix="/api/devises", tags=["Devises"])


@app.get("/")
def root():
    return {"message": "Bienvenue sur REZI API", "version": "1.1.0"}


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
