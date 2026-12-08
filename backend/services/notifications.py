"""
Notifications déclenchées par les événements métier.

`notifier()` enregistre la notification (cloche de l'application), l'envoie en temps réel
si l'utilisateur est connecté (WebSocket) et en push (FCM) s'il a un appareil enregistré.
Une erreur d'envoi (push, WebSocket) n'empêche JAMAIS l'action métier d'aboutir.
"""
import asyncio
import logging

import anyio.from_thread

from sqlalchemy.orm import Session

from models.notification import Notification
from models.user import User

logger = logging.getLogger("rezi.notifications")
_EN_COURS = set()  # références des tâches en cours (évite leur ramassage prématuré)

ICONES = {
    "nouvelle_reservation": "📅", "reservation_confirmee": "✅", "reservation_refusee": "❌",
    "reservation_annulee": "❌", "reservation_terminee": "🏁", "paiement_recu": "💳",
    "nouvel_avis": "⭐", "nouveau_message": "💬", "compte": "🛡️", "nouveau_lead": "🧲", "rendez_vous": "🗓️",
    "offre": "🤝", "transaction": "📁", "intervention": "🛠️",
}


def notification_dict(n: Notification) -> dict:
    return {"id": n.id, "type": n.type, "icon": ICONES.get(n.type, "🔔"), "titre": n.titre, "texte": n.texte,
            "action": n.action, "donnees": n.donnees or {}, "lue": n.lue,
            "created_at": n.created_at.isoformat() if n.created_at else None}


def _diffuser(user_id: int, fcm_token, payload: dict, push: bool):
    """Envoi temps réel + push, hors de la requête (fil séparé, erreurs journalisées)."""
    async def envoyer():
        try:
            from routers.messages import manager
            await manager.send_to_user(user_id, {**payload, "type_notif": payload["type"], "type": "notification"})
        except Exception as e:  # pragma: no cover
            logger.warning("Notification temps réel non envoyée : %s", type(e).__name__)
        if push and fcm_token:
            try:
                from services.firebase_notifications import envoyer_notification
                await envoyer_notification(fcm_token, payload["type"], {"titre": payload["titre"], "message": payload["texte"] or ""})
            except Exception as e:  # pragma: no cover
                logger.warning("Push non envoyé : %s", type(e).__name__)

    def planifier():
        tache = asyncio.get_running_loop().create_task(envoyer())
        _EN_COURS.add(tache)
        tache.add_done_callback(_EN_COURS.discard)

    try:
        asyncio.get_running_loop()
        planifier()
    except RuntimeError:
        # Route synchrone (fil du pool) : la tâche est confiée à la boucle principale, qui
        # possède les connexions WebSocket ; la requête n'attend pas l'envoi.
        try:
            anyio.from_thread.run_sync(planifier)
        except Exception:
            # Hors de l'API (worker Celery) : pas de boucle ni de WebSocket ouvert dans ce processus.
            # La notification est déjà en base (cloche) ; le push part directement.
            try:
                asyncio.run(envoyer())
            except Exception as e:  # pragma: no cover
                logger.warning("Notification non diffusée : %s", type(e).__name__)


def notifier(db: Session, user_id: int, type_: str, titre: str, texte: str = "",
             action: str = None, donnees: dict = None, push: bool = True, enregistrer: bool = True):
    if not user_id:
        return None
    n = None
    if enregistrer:
        n = Notification(user_id=user_id, type=type_, titre=titre[:200], texte=(texte or "")[:1000],
                         action=action, donnees=donnees or {}, lue=False)
        db.add(n)
        db.commit()
        db.refresh(n)
        payload = notification_dict(n)
    else:
        payload = {"id": None, "type": type_, "icon": ICONES.get(type_, "🔔"), "titre": titre, "texte": texte,
                   "action": action, "donnees": donnees or {}, "lue": False}
    user = db.query(User).filter(User.id == user_id).first()
    _diffuser(user_id, user.fcm_token if user else None, payload, push)
    return n
