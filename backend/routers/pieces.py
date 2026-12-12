"""Pièces d'identité et justificatifs : envoyés par la personne, contrôlés par un administrateur.

- Les fichiers sont PRIVÉS (uploads/prive/identites) : aucune adresse publique ; seuls la personne
  elle-même et les administrateurs peuvent les ouvrir, chaque consultation est journalisée.
- Aucune analyse automatique ni service extérieur : l'ancienne « analyse IA » appelait une API tierce
  depuis le navigateur, sans clé, échouait toujours et validait quand même n'importe quelle image.
- Statut : aucune → a_verifier (envoi) → verifiee | refusee (avec motif, la personne peut renvoyer).
"""
import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from routers.auth import get_current_active_user, get_admin_user, user_to_dict
from services import stockage
from services.audit import journaliser
from services.notifications import notifier

router = APIRouter()          # /api/users/me/pieces
router_admin = APIRouter()    # /api/admin/pieces

TYPES = {"carte_identite": "carte_identite_url", "justificatif_domicile": "justificatif_domicile_url"}
LIBELLES = {"carte_identite": "Pièce d'identité", "justificatif_domicile": "Justificatif de domicile"}


def _etat(u: User) -> dict:
    return {"statut": u.pieces_statut or "aucune", "motif": u.pieces_motif,
            "envoyees_le": u.pieces_envoyees_le.isoformat() if u.pieces_envoyees_le else None,
            "pieces": {t: bool(getattr(u, col)) for t, col in TYPES.items()}}


def _admins(db: Session):
    return [x for (x,) in db.query(User.id).filter(User.role == "admin", User.is_active.is_(True)).all()]


@router.get("/me/pieces")
def mes_pieces(user: User = Depends(get_current_active_user)):
    return _etat(user)


@router.post("/me/pieces")
def envoyer_piece(request: Request, type: str = Form(...), fichier: UploadFile = File(...),
                  user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    if type not in TYPES:
        raise HTTPException(400, "Type : carte_identite ou justificatif_domicile")
    chemin, _ = stockage.enregistrer_prive(fichier, "identites", stockage.DOCUMENTS, max_mo=10)
    ancien = getattr(user, TYPES[type])
    setattr(user, TYPES[type], chemin)
    if user.pieces_statut != "verifiee" or type == "carte_identite":
        user.pieces_statut, user.pieces_motif, user.documents_verified = "a_verifier", None, False
    user.pieces_envoyees_le = datetime.now(timezone.utc)
    db.commit()
    # l'ancienne version de CETTE pièce (privée) est remplacée : elle est effacée du disque
    if ancien and ancien.startswith("prive/"):
        try:
            os.remove(stockage.chemin_absolu(ancien))
        except (OSError, HTTPException):
            pass
    journaliser(db, user, "pieces.envoyee", "user", user.id, {"type": type}, request)
    for a in _admins(db):
        if a != user.id:
            notifier(db, a, "pieces_a_verifier", "Pièce à vérifier", f"{user.prenom} {user.nom} — {LIBELLES[type]}",
                     action="admin", donnees={"user_id": user.id})
    return _etat(user)


def _fichier(db: Session, user_id: int, type: str):
    if type not in TYPES:
        raise HTTPException(404, "Pièce inconnue")
    u = db.query(User).filter(User.id == user_id).first()
    chemin = getattr(u, TYPES[type]) if u else None
    if not chemin or not chemin.startswith("prive/"):
        raise HTTPException(404, "Aucune pièce enregistrée")
    complet = stockage.chemin_absolu(chemin)
    if not os.path.exists(complet):
        raise HTTPException(404, "Fichier introuvable")
    return u, complet


@router.get("/me/pieces/{type}")
def voir_ma_piece(type: str, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _, complet = _fichier(db, user.id, type)
    return FileResponse(complet, headers={"Cache-Control": "private, no-store"})


# ── Administration ──
@router_admin.get("")
def pieces_a_verifier(statut: str = "a_verifier", admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    q = db.query(User).filter(User.pieces_statut == statut).order_by(User.pieces_envoyees_le.desc().nullslast()).limit(200)
    return [{**user_to_dict(u), **_etat(u)} for u in q.all()]


@router_admin.get("/{user_id}/{type}")
def voir_piece(user_id: int, type: str, request: Request, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    u, complet = _fichier(db, user_id, type)
    journaliser(db, admin, "pieces.consultee", "user", u.id, {"type": type}, request)
    return FileResponse(complet, headers={"Cache-Control": "private, no-store"})


class Decision(BaseModel):
    decision: str = Field(..., pattern="^(valider|refuser)$")
    motif: Optional[str] = Field(None, max_length=300)


@router_admin.post("/{user_id}/decision")
def decider(user_id: int, data: Decision, request: Request, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(404, "Utilisateur introuvable")
    if not u.carte_identite_url:
        raise HTTPException(400, "Aucune pièce d'identité à vérifier")
    if data.decision == "refuser" and not (data.motif or "").strip():
        raise HTTPException(400, "Indiquez le motif du refus (il est montré à la personne)")
    if data.decision == "valider":
        u.pieces_statut, u.pieces_motif, u.documents_verified = "verifiee", None, True
        notifier(db, u.id, "pieces_verifiees", "Identité vérifiée", "Votre pièce d'identité a été vérifiée par REZI.", action="compte")
    else:
        u.pieces_statut, u.pieces_motif, u.documents_verified = "refusee", data.motif.strip(), False
        notifier(db, u.id, "pieces_refusees", "Pièce d'identité refusée", data.motif.strip(), action="compte")
    db.commit()
    journaliser(db, admin, f"pieces.{data.decision}", "user", u.id, {"motif": u.pieces_motif}, request)
    return {**user_to_dict(u), **_etat(u)}
