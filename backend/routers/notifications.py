"""
REZI — Notifications : centre de notifications (cloche) et jetons push FCM.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from models.notification import Notification
from models.user import User
from routers.auth import get_current_active_user
from services.firebase_notifications import envoyer_notification, envoyer_notification_multiple, NOTIF_TYPES
from services.notifications import notification_dict

router = APIRouter()


class FCMTokenUpdate(BaseModel):
    fcm_token: str = Field(..., max_length=4096)
    platform: Optional[str] = "web"   # web | android | ios


class NotifTest(BaseModel):
    type_notif: str = "nouveau_message"
    donnees: Optional[dict] = {}


# ── Centre de notifications ──
@router.get("/")
def mes_notifications(limit: int = 50, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    notifs = db.query(Notification).filter(Notification.user_id == current_user.id)\
        .order_by(Notification.id.desc()).limit(min(limit, 200)).all()
    non_lues = db.query(Notification).filter(Notification.user_id == current_user.id, Notification.lue.is_(False)).count()
    return {"non_lues": non_lues, "notifications": [notification_dict(n) for n in notifs]}


@router.post("/{notif_id}/lue")
def marquer_lue(notif_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == current_user.id).first()
    if not n:
        raise HTTPException(404, "Notification introuvable")
    n.lue = True
    db.commit()
    return {"message": "Lue"}


@router.post("/tout-lu")
def tout_lu(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == current_user.id, Notification.lue.is_(False))\
        .update({"lue": True}, synchronize_session=False)
    db.commit()
    return {"message": "Toutes les notifications sont lues"}


# ── Jeton push de l'appareil ──
@router.post("/token")
def enregistrer_token(data: FCMTokenUpdate, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Sauvegarder le token FCM après permission accordée"""
    current_user.fcm_token = data.fcm_token
    current_user.fcm_platform = data.platform
    db.commit()
    return {"message": "Token FCM enregistré", "platform": data.platform}


@router.delete("/token")
def supprimer_token(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    current_user.fcm_token = None
    db.commit()
    return {"message": "Désabonné des notifications push"}


@router.post("/test")
async def tester_notification(data: NotifTest, current_user: User = Depends(get_current_active_user)):
    if not current_user.fcm_token:
        raise HTTPException(400, "Aucun token FCM enregistré pour cet utilisateur")
    if data.type_notif not in NOTIF_TYPES:
        raise HTTPException(400, f"Type inconnu. Disponibles: {list(NOTIF_TYPES.keys())}")
    return await envoyer_notification(current_user.fcm_token, data.type_notif, data.donnees)


@router.post("/broadcast")
async def broadcast_notification(data: NotifTest, current_user: User = Depends(get_current_active_user),
                                 db: Session = Depends(get_db)):
    if current_user.role != "admin":
        raise HTTPException(403, "Accès réservé aux admins")
    tokens = [u.fcm_token for u in db.query(User).filter(User.fcm_token.isnot(None)).all()]
    if not tokens:
        raise HTTPException(400, "Aucun token FCM disponible")
    # FCM accepte 500 jetons par envoi : on envoie par lots (avant : les suivants étaient ignorés).
    total = {"success": 0, "failure": 0}
    for i in range(0, len(tokens), 500):
        r = await envoyer_notification_multiple(tokens[i:i + 500], data.type_notif, data.donnees)
        total["success"] += r.get("success", 0)
        total["failure"] += r.get("failure", 0)
    return {**total, "total_tokens": len(tokens)}


# ── Supprimer (après la route /token, pour qu'elle ne soit pas prise pour un identifiant) ──
@router.delete("/")
def supprimer_toutes(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.user_id == current_user.id).delete(synchronize_session=False)
    db.commit()
    return {"message": f"{n} notification(s) supprimée(s)"}


@router.delete("/{notif_id}")
def supprimer_notification(notif_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == current_user.id).delete(synchronize_session=False)
    if not n:
        raise HTTPException(404, "Notification introuvable")
    db.commit()
    return {"message": "Notification supprimée"}
