from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models.residence import Residence
from models.user import User, Favori, DemandeProprietaire
from routers.auth import get_current_user, get_admin_user, user_to_dict

router = APIRouter()
# Mêmes favoris sous /api/favoris (chemin utilisé par le site web et l'application Flutter)
router_favoris = APIRouter()


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    # Jamais l'objet ORM brut : il exposait le hash du mot de passe.
    return user_to_dict(current_user)


# ══ FAVORIS ══
@router.get("/favoris")
def get_favoris(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [{"id": f.id, "user_id": f.user_id, "residence_id": f.residence_id,
             "created_at": str(f.created_at) if f.created_at else None}
            for f in db.query(Favori).filter(Favori.user_id == current_user.id).all()]


@router.post("/favoris/{residence_id}")
def add_favori(residence_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not db.query(Residence).filter(Residence.id == residence_id).first():
        raise HTTPException(404, "Résidence introuvable")
    existing = db.query(Favori).filter(Favori.user_id == current_user.id, Favori.residence_id == residence_id).first()
    if existing:
        return {"message": "Déjà en favoris"}
    db.add(Favori(user_id=current_user.id, residence_id=residence_id))
    db.commit()
    return {"message": "Ajouté"}


@router.delete("/favoris/{residence_id}")
def remove_favori(residence_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Favori).filter(Favori.user_id == current_user.id, Favori.residence_id == residence_id).delete()
    db.commit()
    return {"message": "Retiré"}


@router_favoris.get("")
@router_favoris.get("/")
def favoris_residences(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Résidences favorites complètes (avec `residence_id` pour le site web)."""
    from routers.residences import res_to_dict
    ids = [f.residence_id for f in db.query(Favori).filter(Favori.user_id == current_user.id).all()]
    res = db.query(Residence).filter(Residence.id.in_(ids)).all() if ids else []
    return [{**res_to_dict(r), "residence_id": r.id} for r in res]


router_favoris.post("/{residence_id}")(add_favori)
router_favoris.delete("/{residence_id}")(remove_favori)


# ══ DEVENIR PROPRIÉTAIRE ══
def _demande_dict(d: DemandeProprietaire, db: Session = None) -> dict:
    out = {"id": d.id, "user_id": d.user_id, "statut": d.statut, "donnees": d.donnees or {},
           "created_at": str(d.created_at) if d.created_at else None,
           "traitee_le": str(d.traitee_le) if d.traitee_le else None}
    if db is not None:
        u = db.query(User).filter(User.id == d.user_id).first()
        out["utilisateur"] = user_to_dict(u) if u else None
    return out


@router.post("/demande-proprietaire")
async def demande_proprietaire(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user.role in ("proprietaire", "admin"):
        return {"message": "Vous êtes déjà propriétaire", "statut": "validee"}
    corps = {}
    if (request.headers.get("content-type") or "").startswith("application/json"):
        try:
            corps = await request.json()
        except ValueError:
            corps = {}
    champs = {k: str(v)[:200] for k, v in (corps or {}).items()
              if k in ("type_bien", "ville", "whatsapp", "nb_logements", "message")}
    deja = db.query(DemandeProprietaire).filter(DemandeProprietaire.user_id == current_user.id,
                                                DemandeProprietaire.statut == "en_attente").first()
    if deja:
        deja.donnees = {**(deja.donnees or {}), **champs}
        db.commit()
        return {"message": "Demande déjà en cours d'examen", **_demande_dict(deja)}
    d = DemandeProprietaire(user_id=current_user.id, donnees=champs, statut="en_attente")
    db.add(d)
    db.commit()
    db.refresh(d)
    return {"message": "Demande envoyée : un administrateur va l'examiner", **_demande_dict(d)}


@router.get("/demandes-proprietaire")
def lister_demandes(statut: Optional[str] = "en_attente", admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    q = db.query(DemandeProprietaire)
    if statut:
        q = q.filter(DemandeProprietaire.statut == statut)
    return [_demande_dict(d, db) for d in q.order_by(DemandeProprietaire.created_at).all()]


@router.post("/demandes-proprietaire/{demande_id}/{decision}")
def traiter_demande(demande_id: int, decision: str, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    if decision not in ("valider", "refuser"):
        raise HTTPException(400, "Décision : valider ou refuser")
    d = db.query(DemandeProprietaire).filter(DemandeProprietaire.id == demande_id).with_for_update().first()
    if not d:
        raise HTTPException(404, "Demande introuvable")
    if d.statut != "en_attente":
        raise HTTPException(400, "Demande déjà traitée")
    d.statut = "validee" if decision == "valider" else "refusee"
    d.traitee_par, d.traitee_le = admin.id, datetime.now(timezone.utc)
    if decision == "valider":
        u = db.query(User).filter(User.id == d.user_id).first()
        if u and u.role == "usager":
            u.role = "proprietaire"
    db.commit()
    from services.audit import journaliser
    journaliser(db, admin, f"demande_proprietaire.{d.statut}", "demande_proprietaire", d.id, {"user_id": d.user_id})
    from services.notifications import notifier
    notifier(db, d.user_id, "compte",
             "Vous êtes propriétaire sur REZI" if decision == "valider" else "Demande propriétaire refusée",
             "Vous pouvez publier vos résidences." if decision == "valider" else "Contactez le support pour en savoir plus.",
             action="compte")
    return _demande_dict(d, db)


# ══ ADMINISTRATION ══
@router.get("/")
def lister_utilisateurs(recherche: Optional[str] = None, limit: int = 200, offset: int = 0,
                        admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    """Comptes (admin uniquement), du plus récent au plus ancien."""
    q = db.query(User)
    if recherche:
        s = f"%{recherche}%"
        q = q.filter(User.email.ilike(s) | User.nom.ilike(s) | User.prenom.ilike(s))
    users = q.order_by(User.id.desc()).offset(offset).limit(min(limit, 500)).all()
    return [{**user_to_dict(u), "is_verified": bool(u.is_verified)} for u in users]


# ══ DONNÉES PERSONNELLES (loi ivoirienne n° 2013-450, ARTCI) ══
@router.get("/me/export")
def exporter_mes_donnees(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Droit d'accès : toutes les données liées au compte, en JSON."""
    from models.message import Conversation, Message
    from models.notification import Notification
    from models.paiement import Paiement
    from models.reservation import Reservation, Avis
    from routers.paiements import _paiement_dict
    from routers.reservations import resa_to_dict, avis_to_dict
    from routers.residences import res_to_dict
    from services.notifications import notification_dict
    from sqlalchemy import or_
    uid = current_user.id
    convs = db.query(Conversation).filter(or_(Conversation.user1_id == uid, Conversation.user2_id == uid)).all()
    return {
        "compte": {**user_to_dict(current_user), "is_verified": bool(current_user.is_verified),
                   "fcm_platform": current_user.fcm_platform},
        "residences": [res_to_dict(r) for r in db.query(Residence).filter(Residence.proprietaire_id == uid).all()],
        "reservations": [resa_to_dict(r) for r in db.query(Reservation).filter(Reservation.usager_id == uid).all()],
        "paiements": [_paiement_dict(p) | {"numero_telephone": p.numero_telephone}
                      for p in db.query(Paiement).filter(Paiement.usager_id == uid).all()],
        "avis": [avis_to_dict(a) for a in db.query(Avis).filter(Avis.user_id == uid).all()],
        "favoris": [f.residence_id for f in db.query(Favori).filter(Favori.user_id == uid).all()],
        "messages_envoyes": [{"conversation_id": m.conversation_id, "contenu": m.contenu, "date": m.created_at}
                             for m in db.query(Message).filter(Message.sender_id == uid).all()],
        "conversations": [c.id for c in convs],
        "notifications": [notification_dict(n) for n in db.query(Notification).filter(Notification.user_id == uid).all()],
        "demandes_proprietaire": [_demande_dict(d) for d in db.query(DemandeProprietaire).filter(DemandeProprietaire.user_id == uid).all()],
    }


class SuppressionCompte(BaseModel):
    mot_de_passe: str


@router.post("/me/supprimer")
def supprimer_mon_compte(data: SuppressionCompte, request: Request, current_user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    """Droit à l'effacement : le compte est ANONYMISÉ (nom, email, téléphone, documents, appareil
    effacés ; connexion impossible). Les réservations, paiements et avis restent pour la
    comptabilité et les autres parties, rattachés à « Compte supprimé ». Les annonces du compte
    sont retirées de la recherche."""
    import uuid as _uuid
    from routers.auth import verify_password, hash_password
    from models.message import Message
    from models.notification import Notification
    from services.audit import journaliser
    if current_user.role == "admin":
        raise HTTPException(400, "Un compte administrateur ne peut pas être supprimé ainsi")
    if not verify_password(data.mot_de_passe, current_user.hashed_password):
        raise HTTPException(400, "Mot de passe incorrect")
    uid = current_user.id
    current_user.email = f"supprime-{uid}-{_uuid.uuid4().hex[:8]}@compte-supprime.invalid"
    current_user.nom, current_user.prenom = "supprimé", "Compte"
    current_user.telephone = None
    current_user.carte_identite_url = current_user.justificatif_domicile_url = None
    current_user.fcm_token = None
    current_user.hashed_password = hash_password(_uuid.uuid4().hex)
    current_user.is_active = False
    current_user.token_version = (current_user.token_version or 0) + 1
    db.query(Favori).filter(Favori.user_id == uid).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.user_id == uid).delete(synchronize_session=False)
    db.query(Message).filter(Message.sender_id == uid).update({"contenu": "[message supprimé]"}, synchronize_session=False)
    db.query(Residence).filter(Residence.proprietaire_id == uid, Residence.archived_at.is_(None))\
        .update({"archived_at": datetime.now(timezone.utc), "disponible": False}, synchronize_session=False)
    db.commit()
    journaliser(db, uid, "compte.supprime", "user", uid, None, request)
    return {"message": "Votre compte a été supprimé"}
