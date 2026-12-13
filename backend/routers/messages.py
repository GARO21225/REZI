"""
Messagerie : conversations directes et de groupe, temps réel (WebSocket), pièces jointes
privées, recherche, statut de lecture par participant, messages système, visioconférence.

Les droits reposent sur la table participants_conversation (vérifiée à CHAQUE action) ;
les champs user1_id / user2_id restent remplis pour les conversations directes (compatibilité).
"""
import logging
import secrets
from datetime import datetime, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models.message import Message, Conversation, ParticipantConversation
from models.user import User
from routers.auth import get_current_active_user
from services import stockage

router = APIRouter()
logger = logging.getLogger("rezi.messages")


# ══ GESTIONNAIRE DE CONNEXIONS WEBSOCKET ══
class ConnectionManager:
    def __init__(self):
        self.active: Dict[int, List[WebSocket]] = {}

    async def connect(self, user_id: int, ws: WebSocket):
        await ws.accept()
        self.active.setdefault(user_id, []).append(ws)

    def disconnect(self, user_id: int, ws: WebSocket):
        if user_id in self.active:
            self.active[user_id] = [w for w in self.active[user_id] if w != ws]
            if not self.active[user_id]:
                del self.active[user_id]

    async def send_to_user(self, user_id: int, data: dict):
        if user_id in self.active:
            dead = []
            for ws in self.active[user_id]:
                try:
                    await ws.send_json(data)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                self.disconnect(user_id, ws)

    def is_online(self, user_id: int) -> bool:
        return user_id in self.active and len(self.active[user_id]) > 0

    def online_users(self) -> List[int]:
        return list(self.active.keys())


manager = ConnectionManager()


# ══ Participants ══
def participants(db: Session, conv_id: int) -> List[ParticipantConversation]:
    return db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv_id,
                                                    ParticipantConversation.actif.is_(True)).all()


def _conversation_de(db: Session, conv_id, user_id: int):
    """La conversation si `user_id` y participe (actif), sinon None."""
    try:
        conv_id = int(conv_id)
    except (TypeError, ValueError):
        return None
    p = db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv_id,
                                                 ParticipantConversation.user_id == user_id,
                                                 ParticipantConversation.actif.is_(True)).first()
    return db.query(Conversation).filter(Conversation.id == conv_id).first() if p else None


def _exiger(db: Session, conv_id: int, user: User) -> Conversation:
    conv = _conversation_de(db, conv_id, user.id)
    if not conv:
        raise HTTPException(404, "Conversation introuvable")
    return conv


def _efface_pour(db: Session, conv_id: int, user_id: int) -> int:
    p = db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv_id,
                                                 ParticipantConversation.user_id == user_id).first()
    return (p.efface_jusqu_a_id or 0) if p else 0


def _message_dict(m: Message, sender: Optional[User] = None) -> dict:
    return {
        "id": m.id, "conversation_id": m.conversation_id, "sender_id": m.sender_id,
        "sender_nom": f"{sender.prenom} {sender.nom}" if sender else ("REZI" if m.type == "systeme" else "—"),
        "contenu": m.contenu, "type": m.type, "lu": m.lu,
        "fichier": {"nom": m.fichier_nom, "taille": m.fichier_taille} if m.type == "fichier" else None,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


async def diffuser(db: Session, conv: Conversation, m: Message, sender: Optional[User]):
    """Envoie le message à tous les participants connectés ; push pour les autres (hors expéditeur)."""
    payload = {**_message_dict(m, sender), "type": "message", "type_message": m.type}
    for p in participants(db, conv.id):
        if manager.is_online(p.user_id):
            await manager.send_to_user(p.user_id, {**payload, "confirmed": True} if p.user_id == m.sender_id else payload)
        elif p.user_id != m.sender_id and m.type != "systeme":
            from services.notifications import notifier
            notifier(db, p.user_id, "nouveau_message", conv.titre or "Nouveau message",
                     f"{payload['sender_nom']} : {m.contenu[:80]}", action="message",
                     donnees={"conversation_id": conv.id}, enregistrer=False)


def _enregistrer(db: Session, conv: Conversation, sender_id: Optional[int], contenu: str, type_: str = "texte", **fichier) -> Message:
    m = Message(conversation_id=conv.id, sender_id=sender_id, contenu=contenu, type=type_, lu=False,
                created_at=datetime.now(timezone.utc), **fichier)
    db.add(m)
    conv.dernier_message = contenu if type_ != "fichier" else f"📎 {fichier.get('fichier_nom')}"
    conv.derniere_activite = datetime.now(timezone.utc)
    db.flush()
    if sender_id:   # l'expéditeur a lu son propre message
        db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv.id,
                                                 ParticipantConversation.user_id == sender_id)\
            .update({"dernier_lu_id": m.id}, synchronize_session=False)
    db.commit()
    db.refresh(m)
    return m


def _marquer_lu(db: Session, conv_id: int, user_id: int):
    dernier = db.query(func.max(Message.id)).filter(Message.conversation_id == conv_id).scalar() or 0
    db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv_id,
                                             ParticipantConversation.user_id == user_id)\
        .update({"dernier_lu_id": dernier}, synchronize_session=False)
    # Compatibilité (conversations directes) : drapeau « lu » sur les messages reçus
    db.query(Message).filter(Message.conversation_id == conv_id, Message.sender_id != user_id,
                             Message.lu.is_(False)).update({"lu": True}, synchronize_session=False)
    db.commit()


# ══ WEBSOCKET ══
@router.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: int, token: str = Query(...), db: Session = Depends(get_db)):
    from routers.auth import utilisateur_depuis_jeton
    utilisateur = utilisateur_depuis_jeton(token, db)
    if not utilisateur or utilisateur.id != user_id:
        await websocket.close(code=4001)
        return
    await manager.connect(user_id, websocket)
    await _notify_online_status(user_id, True, db)
    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")
            if msg_type == "message":
                await handle_new_message(user_id, data, db)
            elif msg_type == "typing":
                conv = _conversation_de(db, data.get("conversation_id"), user_id)
                if conv:
                    for p in participants(db, conv.id):
                        if p.user_id != user_id:
                            await manager.send_to_user(p.user_id, {"type": "typing", "user_id": user_id,
                                                                   "conversation_id": conv.id,
                                                                   "is_typing": bool(data.get("is_typing", False))})
            elif msg_type == "read":
                conv = _conversation_de(db, data.get("conversation_id"), user_id)
                if conv:
                    _marquer_lu(db, conv.id, user_id)
            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})
            elif isinstance(msg_type, str) and msg_type.startswith("appel."):
                from routers import appels
                await appels.recevoir(user_id, data)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("WebSocket fermé sur erreur : %s", type(e).__name__)
        db.rollback()
    finally:
        manager.disconnect(user_id, websocket)
        if not manager.is_online(user_id):
            await _notify_online_status(user_id, False, db)
            from routers import appels
            await appels.deconnexion(user_id)


async def handle_new_message(sender_id: int, data: dict, db: Session):
    contenu = str(data.get("contenu") or "").strip()[:5000]
    conv = _conversation_de(db, data.get("conversation_id"), sender_id)
    if not conv or not contenu:
        return
    m = _enregistrer(db, conv, sender_id, contenu)
    await diffuser(db, conv, m, db.query(User).filter(User.id == sender_id).first())


async def _notify_online_status(user_id: int, is_online: bool, db: Session):
    """Prévenir les contacts (participants des mêmes conversations) du changement de présence."""
    convs = [p.conversation_id for p in db.query(ParticipantConversation).filter(
        ParticipantConversation.user_id == user_id, ParticipantConversation.actif.is_(True)).all()]
    contacts = {p.user_id for p in db.query(ParticipantConversation).filter(
        ParticipantConversation.conversation_id.in_(convs), ParticipantConversation.actif.is_(True)).all()} - {user_id} if convs else set()
    for uid in contacts:
        await manager.send_to_user(uid, {"type": "presence", "user_id": user_id, "online": is_online})


# ══ REST ══
@router.get("/conversations")
def get_conversations(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    mes = db.query(ParticipantConversation).filter(ParticipantConversation.user_id == current_user.id,
                                                   ParticipantConversation.actif.is_(True)).all()
    efface = {p.conversation_id: p.efface_jusqu_a_id or 0 for p in mes}
    lu = {p.conversation_id: max(p.dernier_lu_id or 0, efface[p.conversation_id]) for p in mes}
    convs = db.query(Conversation).filter(Conversation.id.in_(lu)).order_by(Conversation.derniere_activite.desc()).all() if lu else []
    derniers = dict(db.query(Message.conversation_id, func.max(Message.id)).filter(Message.conversation_id.in_(lu))
                    .group_by(Message.conversation_id).all()) if lu else {}
    result = []
    for conv in convs:
        if efface[conv.id] and (derniers.get(conv.id) or 0) <= efface[conv.id]:
            continue   # supprimée pour moi, et rien de nouveau depuis
        membres = participants(db, conv.id)
        autres = [p.user_id for p in membres if p.user_id != current_user.id]
        unread = db.query(Message).filter(Message.conversation_id == conv.id, Message.id > lu[conv.id],
                                          or_(Message.sender_id != current_user.id, Message.sender_id.is_(None))).count()
        item = {"id": conv.id, "type": conv.type, "titre": conv.titre, "residence_titre": conv.residence_titre,
                "dernier_message": conv.dernier_message,
                "derniere_activite": conv.derniere_activite.isoformat() if conv.derniere_activite else None,
                "non_lus": unread, "nb_participants": len(membres)}
        if conv.type == "directe" and autres:
            other = db.query(User).filter(User.id == autres[0]).first()
            item["other_user"] = {"id": other.id, "nom": other.nom, "prenom": other.prenom,
                                  "initiales": f"{other.prenom[:1]}{other.nom[:1]}", "online": manager.is_online(other.id)}
        else:
            item["other_user"] = {"id": None, "nom": "", "prenom": conv.titre or "Groupe",
                                  "initiales": (conv.titre or "G")[:2].upper(), "online": any(manager.is_online(u) for u in autres)}
        result.append(item)
    return result


@router.get("/conversations/{conv_id}/messages")
def get_messages(conv_id: int, limit: int = 50, before_id: Optional[int] = None,
                 current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _exiger(db, conv_id, current_user)
    q = db.query(Message).filter(Message.conversation_id == conv_id, Message.id > _efface_pour(db, conv_id, current_user.id))
    if before_id:
        q = q.filter(Message.id < before_id)
    msgs = q.order_by(Message.id.desc()).limit(min(limit, 200)).all()
    _marquer_lu(db, conv_id, current_user.id)
    envoyeurs = {u.id: u for u in db.query(User).filter(User.id.in_({m.sender_id for m in msgs if m.sender_id})).all()}
    return [_message_dict(m, envoyeurs.get(m.sender_id)) for m in reversed(msgs)]


@router.post("/conversations")
def start_conversation(other_user_id: int, residence_id: Optional[int] = None,
                       current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Démarrer ou récupérer la conversation DIRECTE avec un autre utilisateur."""
    if other_user_id == current_user.id:
        raise HTTPException(400, "Impossible de démarrer une conversation avec soi-même")
    autre = db.query(User).filter(User.id == other_user_id, User.is_active.is_(True)).first()
    if not autre:
        raise HTTPException(404, "Utilisateur introuvable")
    existing = db.query(Conversation).filter(Conversation.type == "directe", or_(
        and_(Conversation.user1_id == current_user.id, Conversation.user2_id == other_user_id),
        and_(Conversation.user1_id == other_user_id, Conversation.user2_id == current_user.id))).first()
    if existing:
        return {"id": existing.id, "existing": True}
    residence_titre = None
    if residence_id:
        from models.residence import Residence
        res = db.query(Residence).filter(Residence.id == residence_id).first()
        residence_titre = res.titre if res else None
    conv = Conversation(type="directe", user1_id=current_user.id, user2_id=other_user_id, cree_par=current_user.id,
                        residence_titre=residence_titre, derniere_activite=datetime.now(timezone.utc))
    db.add(conv)
    db.flush()
    for uid in (current_user.id, other_user_id):
        db.add(ParticipantConversation(conversation_id=conv.id, user_id=uid, role="membre"))
    db.commit()
    return {"id": conv.id, "existing": False}


class GroupeIn(BaseModel):
    titre: str = Field(..., min_length=2, max_length=200)
    emails: List[EmailStr] = Field(..., min_length=1, max_length=50)


@router.post("/groupes")
async def creer_groupe(data: GroupeIn, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    membres = db.query(User).filter(User.email.in_([e.lower() for e in data.emails]), User.is_active.is_(True)).all()
    inconnus = sorted({e.lower() for e in data.emails} - {u.email for u in membres})
    if inconnus:
        raise HTTPException(404, f"Aucun compte REZI pour : {', '.join(inconnus)}")
    conv = Conversation(type="groupe", titre=data.titre, user1_id=current_user.id, cree_par=current_user.id,
                        derniere_activite=datetime.now(timezone.utc))
    db.add(conv)
    db.flush()
    db.add(ParticipantConversation(conversation_id=conv.id, user_id=current_user.id, role="admin"))
    for u in membres:
        if u.id != current_user.id:
            db.add(ParticipantConversation(conversation_id=conv.id, user_id=u.id, role="membre"))
    db.commit()
    m = _enregistrer(db, conv, None, f"{current_user.prenom} a créé le groupe « {data.titre} ».", "systeme")
    await diffuser(db, conv, m, None)
    return {"id": conv.id, "titre": conv.titre, "participants": [p.user_id for p in participants(db, conv.id)]}


class ParticipantIn(BaseModel):
    email: EmailStr


@router.get("/conversations/{conv_id}/participants")
def lister_participants(conv_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _exiger(db, conv_id, current_user)
    ps = participants(db, conv_id)
    users = {u.id: u for u in db.query(User).filter(User.id.in_([p.user_id for p in ps])).all()}
    return [{"user_id": p.user_id, "nom": f"{users[p.user_id].prenom} {users[p.user_id].nom}", "role": p.role,
             "en_ligne": manager.is_online(p.user_id)} for p in ps if p.user_id in users]


def _admin_groupe(db, conv, user):
    if conv.type != "groupe":
        raise HTTPException(400, "Réservé aux conversations de groupe")
    p = db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv.id,
                                                 ParticipantConversation.user_id == user.id).first()
    if not p or p.role != "admin":
        raise HTTPException(403, "Réservé aux administrateurs du groupe")


@router.post("/conversations/{conv_id}/participants")
async def ajouter_participant(conv_id: int, data: ParticipantIn, current_user: User = Depends(get_current_active_user),
                              db: Session = Depends(get_db)):
    conv = _exiger(db, conv_id, current_user)
    _admin_groupe(db, conv, current_user)
    u = db.query(User).filter(User.email == data.email.lower(), User.is_active.is_(True)).first()
    if not u:
        raise HTTPException(404, "Aucun compte REZI avec cet email")
    p = db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv.id,
                                                 ParticipantConversation.user_id == u.id).first()
    if p:
        p.actif = True
    else:
        db.add(ParticipantConversation(conversation_id=conv.id, user_id=u.id, role="membre"))
    db.commit()
    m = _enregistrer(db, conv, None, f"{u.prenom} {u.nom} a rejoint le groupe.", "systeme")
    await diffuser(db, conv, m, None)
    return {"message": "Participant ajouté"}


@router.delete("/conversations/{conv_id}/participants/{user_id}")
async def retirer_participant(conv_id: int, user_id: int, current_user: User = Depends(get_current_active_user),
                              db: Session = Depends(get_db)):
    """Un administrateur retire un membre ; chacun peut quitter un groupe (user_id = soi)."""
    conv = _exiger(db, conv_id, current_user)
    if user_id != current_user.id:
        _admin_groupe(db, conv, current_user)
    elif conv.type != "groupe":
        raise HTTPException(400, "On ne quitte pas une conversation directe")
    p = db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv.id,
                                                 ParticipantConversation.user_id == user_id, ParticipantConversation.actif.is_(True)).first()
    if not p:
        raise HTTPException(404, "Participant introuvable")
    p.actif = False     # l'historique reste, l'accès cesse
    db.commit()
    u = db.query(User).filter(User.id == user_id).first()
    m = _enregistrer(db, conv, None, f"{u.prenom} {u.nom} a quitté le groupe.", "systeme")
    await diffuser(db, conv, m, None)
    return {"message": "Participant retiré"}


@router.post("/conversations/{conv_id}/fichiers")
async def envoyer_fichier(conv_id: int, fichier: UploadFile = File(...), legende: Optional[str] = None,
                          current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Pièce jointe (PDF ou image, 15 Mo) : fichier privé, téléchargeable par les seuls participants."""
    conv = _exiger(db, conv_id, current_user)
    chemin, taille = stockage.enregistrer_prive(fichier, f"messages/{conv.id}", max_mo=15)
    nom = (fichier.filename or "piece-jointe")[:200]
    m = _enregistrer(db, conv, current_user.id, (legende or nom)[:5000], "fichier",
                     fichier_chemin=chemin, fichier_nom=nom, fichier_taille=taille)
    await diffuser(db, conv, m, current_user)
    return _message_dict(m, current_user)


@router.get("/conversations/{conv_id}/fichiers/{message_id}")
def telecharger_fichier(conv_id: int, message_id: int, current_user: User = Depends(get_current_active_user),
                        db: Session = Depends(get_db)):
    _exiger(db, conv_id, current_user)
    m = db.query(Message).filter(Message.id == message_id, Message.conversation_id == conv_id, Message.type == "fichier").first()
    if not m:
        raise HTTPException(404, "Pièce jointe introuvable")
    return FileResponse(stockage.chemin_absolu(m.fichier_chemin), filename=m.fichier_nom,
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.post("/support")
async def contacter_support(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Conversation avec l'administration REZI (tous les comptes administrateurs actifs) : la même à chaque fois,
    rattachée à l'utilisateur. Remplace l'ancien « support » du site, qui affichait des réponses automatiques
    sans que personne ne reçoive les messages."""
    titre = f"Support REZI — {current_user.prenom} {current_user.nom}".strip()[:200]
    conv = db.query(Conversation).filter(Conversation.type == "support", Conversation.cree_par == current_user.id).first()
    admins = db.query(User).filter(User.is_active.is_(True), User.role == "admin", User.id != current_user.id).all()
    if not conv:
        if not admins:
            raise HTTPException(503, "Aucun administrateur n'est disponible pour le moment")
        conv = Conversation(type="support", titre=titre, user1_id=current_user.id, cree_par=current_user.id,
                            derniere_activite=datetime.now(timezone.utc))
        db.add(conv)
        db.flush()
        db.add(ParticipantConversation(conversation_id=conv.id, user_id=current_user.id, role="membre"))
    deja = {p.user_id for p in db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv.id).all()}
    for a in admins:   # un nouvel administrateur rejoint les conversations de support existantes
        if a.id not in deja:
            db.add(ParticipantConversation(conversation_id=conv.id, user_id=a.id, role="admin"))
    db.commit()
    return {"id": conv.id, "titre": conv.titre}


@router.delete("/conversations/{conv_id}")
def supprimer_conversation(conv_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Supprime la conversation POUR MOI : elle disparaît de ma liste avec ses messages ; les autres
    participants gardent la leur. Elle réapparaît (vide de l'ancien historique) si un nouveau message arrive."""
    _exiger(db, conv_id, current_user)
    dernier = db.query(func.max(Message.id)).filter(Message.conversation_id == conv_id).scalar() or 0
    db.query(ParticipantConversation).filter(ParticipantConversation.conversation_id == conv_id,
                                             ParticipantConversation.user_id == current_user.id)\
        .update({"efface_jusqu_a_id": dernier, "dernier_lu_id": dernier}, synchronize_session=False)
    db.commit()
    return {"message": "Conversation supprimée"}


@router.delete("/{message_id}")
async def supprimer_message(message_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Retire un message que J'AI envoyé, pour tout le monde : il est remplacé par « Message supprimé »
    et sa pièce jointe est effacée du serveur."""
    import os
    m = db.query(Message).filter(Message.id == message_id).first()
    if not m or not _conversation_de(db, m.conversation_id, current_user.id):
        raise HTTPException(404, "Message introuvable")
    if m.sender_id != current_user.id or m.type == "systeme":
        raise HTTPException(403, "Vous ne pouvez supprimer que vos propres messages")
    if m.fichier_chemin:
        try:
            os.remove(stockage.chemin_absolu(m.fichier_chemin))
        except (OSError, HTTPException):
            pass
    m.contenu, m.type = "🚫 Message supprimé", "texte"
    m.fichier_chemin = m.fichier_nom = m.fichier_taille = None
    conv = db.query(Conversation).filter(Conversation.id == m.conversation_id).first()
    dernier = db.query(func.max(Message.id)).filter(Message.conversation_id == m.conversation_id).scalar()
    if conv and dernier == m.id:
        conv.dernier_message = m.contenu
    db.commit()
    for p in participants(db, m.conversation_id):
        await manager.send_to_user(p.user_id, {"type": "message_supprime", "id": m.id, "conversation_id": m.conversation_id})
    return {"message": "Message supprimé"}


@router.get("/recherche")
def rechercher(q: str = Query(..., min_length=2, max_length=100), current_user: User = Depends(get_current_active_user),
               db: Session = Depends(get_db)):
    """Recherche dans les messages des conversations auxquelles on participe."""
    convs = [p.conversation_id for p in db.query(ParticipantConversation).filter(
        ParticipantConversation.user_id == current_user.id, ParticipantConversation.actif.is_(True)).all()]
    if not convs:
        return []
    motif = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    efface = {p.conversation_id: p.efface_jusqu_a_id or 0 for p in db.query(ParticipantConversation).filter(
        ParticipantConversation.user_id == current_user.id, ParticipantConversation.conversation_id.in_(convs)).all()}
    msgs = db.query(Message).filter(Message.conversation_id.in_(convs), Message.type != "systeme",
                                    Message.contenu.ilike(motif, escape="\\")).order_by(Message.id.desc()).limit(200).all()
    msgs = [m for m in msgs if m.id > efface.get(m.conversation_id, 0)][:50]
    envoyeurs = {u.id: u for u in db.query(User).filter(User.id.in_({m.sender_id for m in msgs if m.sender_id})).all()}
    return [_message_dict(m, envoyeurs.get(m.sender_id)) for m in msgs]


@router.post("/conversations/{conv_id}/visio")
async def lancer_visio(conv_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Lien de visioconférence Jitsi Meet (serveur configurable, JITSI_URL ; nom de salle imprévisible)."""
    conv = _exiger(db, conv_id, current_user)
    lien = f"{settings.JITSI_URL.rstrip('/')}/REZI-{conv.id}-{secrets.token_urlsafe(12)}"
    m = _enregistrer(db, conv, None, f"{current_user.prenom} a lancé une visioconférence : {lien}", "systeme")
    await diffuser(db, conv, m, None)
    return {"url": lien}


@router.get("/online-users")
def get_online_users(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Contacts en ligne (uniquement les personnes avec qui l'on partage une conversation)."""
    convs = [p.conversation_id for p in db.query(ParticipantConversation).filter(
        ParticipantConversation.user_id == current_user.id, ParticipantConversation.actif.is_(True)).all()]
    contacts = {p.user_id for p in db.query(ParticipantConversation).filter(
        ParticipantConversation.conversation_id.in_(convs)).all()} - {current_user.id} if convs else set()
    return {"online": [u for u in manager.online_users() if u in contacts]}

