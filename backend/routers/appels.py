"""Appels audio / vidéo intégrés (personne à personne), comme WhatsApp — WebRTC, sans service extérieur.

- La vidéo et le son passent DIRECTEMENT entre les deux appareils (chiffrés par WebRTC, DTLS-SRTP).
  REZI ne fait que la mise en relation (« signalisation ») par la connexion temps réel de la messagerie.
- Quand les réseaux mobiles empêchent la connexion directe, le relais coturn (BSD-3, auto-hébergé, service
  `turn` du docker-compose) relaie le flux, toujours chiffré de bout en bout. Identifiants TURN temporaires
  (1 h), signés par un secret partagé que le conteneur coturn génère lui-même (aucune configuration).
- Seuls les participants actifs d'une conversation à deux peuvent s'appeler (groupes : visioconférence).
- Chaque appel laisse une trace dans la conversation (« Appel vidéo · 3 min 12 s », « Appel manqué »).
- Un seul processus uvicorn (docker-compose) : les appels en cours sont gardés en mémoire.
"""
import asyncio
import base64
import hashlib
import hmac
import logging
import os
import secrets
import time
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models.user import User
from routers.auth import get_current_active_user

router = APIRouter()
logger = logging.getLogger("rezi.appels")

SONNERIE_S = 45
APPELS: dict = {}     # appel_id → {conv_id, appelant, appele, video, etat, debut, cree}


def _secret_turn() -> str:
    """Secret partagé avec coturn : variable TURN_SECRET, sinon fichier écrit par le conteneur coturn."""
    if os.getenv("TURN_SECRET"):
        return os.getenv("TURN_SECRET")
    try:
        with open(os.getenv("TURN_SECRET_FICHIER", "/run/turn/cle"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def serveurs_ice(user_id: int) -> list:
    """STUN + TURN de NOTRE serveur (coturn). Identifiants TURN valables 1 h (mécanisme « REST API » de coturn)."""
    hote = os.getenv("TURN_HOST") or urlparse(settings.APP_URL or "").hostname
    if not hote:
        return []
    port = os.getenv("TURN_PORT", "3478")
    serveurs = [{"urls": [f"stun:{hote}:{port}"]}]
    secret = _secret_turn()
    if secret:
        nom = f"{int(time.time()) + 3600}:{user_id}"
        mdp = base64.b64encode(hmac.new(secret.encode(), nom.encode(), hashlib.sha1).digest()).decode()
        serveurs.append({"urls": [f"turn:{hote}:{port}?transport=udp", f"turn:{hote}:{port}?transport=tcp"],
                         "username": nom, "credential": mdp})
    return serveurs


class AppelIn(BaseModel):
    conversation_id: int
    video: bool = True


def _nom(u: Optional[User]) -> str:
    return f"{u.prenom} {u.nom}".strip() if u else "Quelqu'un"


def _duree(s: float) -> str:
    s = int(s)
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


async def _trace(conv_id: int, texte: str):
    """Message système dans la conversation (historique des appels)."""
    from database import SessionLocal
    from routers.messages import Conversation, _enregistrer, diffuser
    db = SessionLocal()
    try:
        conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
        if conv:
            m = _enregistrer(db, conv, None, texte, "systeme")
            await diffuser(db, conv, m, None)
    except Exception as e:
        logger.warning("Trace d'appel non enregistrée : %s", type(e).__name__)
        db.rollback()
    finally:
        db.close()


async def _terminer(appel_id: str, etat: str, par: Optional[int] = None):
    from routers.messages import manager
    a = APPELS.pop(appel_id, None)
    if not a:
        return
    nature = "vidéo" if a["video"] else "audio"
    for uid in (a["appelant"], a["appele"]):
        if uid != par:
            await manager.send_to_user(uid, {"type": "appel.fin", "appel_id": appel_id, "raison": etat})
    if etat == "termine" and a.get("debut"):
        texte = f"📞 Appel {nature} · {_duree(time.time() - a['debut'])}"
    elif etat == "refuse":
        texte = f"📞 Appel {nature} refusé"
    else:
        texte = f"📞 Appel {nature} manqué"
    await _trace(a["conv_id"], texte)


async def _expirer(appel_id: str):
    await asyncio.sleep(SONNERIE_S)
    a = APPELS.get(appel_id)
    if a and a["etat"] == "sonne":
        await _terminer(appel_id, "manque")


@router.get("/ice")
def ice(current_user: User = Depends(get_current_active_user)):
    return {"ice_servers": serveurs_ice(current_user.id)}


@router.post("/")
async def appeler(data: AppelIn, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    from routers.messages import _exiger, manager, participants
    conv = _exiger(db, data.conversation_id, current_user)
    autres = [p.user_id for p in participants(db, conv.id) if p.user_id != current_user.id]
    if len(autres) != 1:
        raise HTTPException(400, "Les appels intégrés se font à deux ; pour un groupe, utilisez la visioconférence.")
    appele = autres[0]
    if any(current_user.id in (a["appelant"], a["appele"]) or appele in (a["appelant"], a["appele"]) for a in APPELS.values()):
        raise HTTPException(409, "Un appel est déjà en cours.")
    appel_id = secrets.token_urlsafe(16)
    APPELS[appel_id] = {"conv_id": conv.id, "appelant": current_user.id, "appele": appele, "video": data.video,
                        "etat": "sonne", "debut": None, "cree": time.time()}
    evt = {"type": "appel.entrant", "appel_id": appel_id, "conversation_id": conv.id, "video": data.video,
           "de": {"id": current_user.id, "nom": _nom(current_user)}}
    if manager.is_online(appele):
        await manager.send_to_user(appele, evt)
    from services.notifications import notifier
    notifier(db, appele, "appel", f"📞 Appel {'vidéo' if data.video else 'audio'}", f"{_nom(current_user)} vous appelle",
             action="message", donnees={"conversation_id": conv.id, "appel_id": appel_id}, enregistrer=False)
    asyncio.create_task(_expirer(appel_id))
    return {"appel_id": appel_id, "ice_servers": serveurs_ice(current_user.id), "en_ligne": manager.is_online(appele)}


async def recevoir(user_id: int, data: dict):
    """Messages d'appel reçus par la connexion temps réel (routers/messages.py)."""
    from routers.messages import manager
    appel_id = str(data.get("appel_id") or "")
    a = APPELS.get(appel_id)
    if not a or user_id not in (a["appelant"], a["appele"]):
        return
    autre = a["appele"] if user_id == a["appelant"] else a["appelant"]
    t = data.get("type")
    if t == "appel.accepter" and user_id == a["appele"] and a["etat"] == "sonne":
        a["etat"], a["debut"] = "en_cours", time.time()
        await manager.send_to_user(autre, {"type": "appel.accepte", "appel_id": appel_id})
    elif t == "appel.refuser" and a["etat"] == "sonne":
        await _terminer(appel_id, "refuse" if user_id == a["appele"] else "manque", par=user_id)
    elif t == "appel.raccrocher":
        await _terminer(appel_id, "termine" if a["etat"] == "en_cours" else "manque", par=user_id)
    elif t == "appel.signal" and isinstance(data.get("donnees"), dict):
        # Offre / réponse SDP et candidats ICE : relayés tels quels à l'AUTRE participant seulement.
        donnees = data["donnees"]
        if len(str(donnees)) <= 20000:
            await manager.send_to_user(autre, {"type": "appel.signal", "appel_id": appel_id, "donnees": donnees})


async def deconnexion(user_id: int):
    """Plus aucune connexion pour cette personne : ses appels en cours s'arrêtent."""
    for appel_id, a in list(APPELS.items()):
        if user_id in (a["appelant"], a["appele"]) and a["etat"] == "en_cours":
            await _terminer(appel_id, "termine", par=user_id)
