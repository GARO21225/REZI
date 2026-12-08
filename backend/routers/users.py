from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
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
