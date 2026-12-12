"""
Limitation de débit (anti force brute, anti envoi massif d'emails), stockée en base pour
être partagée entre processus. Usage :

    limiter(db, request, "login", email=email)   # lève 429 si la limite est atteinte
    noter(db, "login", request, email=email)     # enregistre une tentative (ex. échec)
"""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from config import settings
from models.securite import TentativeAcces

# action : (nombre max par email/compte, nombre max par IP, fenêtre en minutes)
LIMITES = {
    "login": (10, 50, 15),          # échecs de connexion
    "otp": (5, 20, 60),             # demandes de code d'inscription
    "reset": (5, 20, 60),           # demandes de code de réinitialisation
    "code": (20, 40, 15),           # saisies de code (en plus des 5 essais par code)
    "residence": (20, 0, 24 * 60),  # annonces publiées par compte et par jour
    "social": (0, 60, 15),          # connexions Google / Apple par adresse IP
}


def ip_client(request: Request) -> str:
    # Derrière nginx (seul à joindre le backend), l'adresse réelle est dans X-Real-IP.
    if settings.TRUST_PROXY_HEADERS:
        ip = request.headers.get("x-real-ip")
        if ip:
            return ip.strip()
    return request.client.host if request.client else "inconnue"


def _cles(action: str, request: Request, compte: str = None):
    cles = []
    max_compte, max_ip, _ = LIMITES[action]
    if compte and max_compte:
        cles.append((f"{action}-compte:{compte.lower().strip()}", max_compte))
    if request is not None and max_ip:
        cles.append((f"{action}-ip:{ip_client(request)}", max_ip))
    return cles


def limiter(db: Session, request: Request, action: str, compte: str = None):
    fenetre = datetime.now(timezone.utc) - timedelta(minutes=LIMITES[action][2])
    for cle, maximum in _cles(action, request, compte):
        nb = db.query(TentativeAcces).filter(TentativeAcces.cle == cle, TentativeAcces.created_at > fenetre).count()
        if nb >= maximum:
            raise HTTPException(
                429, "Trop de tentatives. Réessayez dans quelques minutes.",
                headers={"Retry-After": str(LIMITES[action][2] * 60)},
            )


def noter(db: Session, action: str, request: Request, compte: str = None):
    for cle, _ in _cles(action, request, compte):
        db.add(TentativeAcces(cle=cle))
    # Ménage : les traces de plus de 2 jours ne servent plus.
    db.query(TentativeAcces).filter(
        TentativeAcces.created_at < datetime.now(timezone.utc) - timedelta(days=2)
    ).delete(synchronize_session=False)
    db.commit()


def oublier(db: Session, action: str, compte: str):
    """Après un succès (ex. connexion réussie), les échecs du compte sont effacés."""
    db.query(TentativeAcces).filter(TentativeAcces.cle == f"{action}-compte:{compte.lower().strip()}").delete(
        synchronize_session=False)
    db.commit()
