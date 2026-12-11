"""
Réservations et avis.

Règles (backlog P1-06) :
  - dates futures, au moins une nuit, au plus 365 ; 1 ≤ nb_personnes ≤ capacité ;
  - aucune double réservation : la résidence est verrouillée (SELECT … FOR UPDATE)
    pendant la vérification des chevauchements, ce qui sérialise les demandes concurrentes ;
  - transitions de statut contrôlées (voir TRANSITIONS) : le propriétaire confirme, refuse,
    termine (après la date de fin) ; le locataire peut annuler avant son arrivée ;
  - un avis = un séjour terminé de l'auteur, un seul avis par séjour (table `avis`).
"""
from datetime import datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import and_
from sqlalchemy.orm import Session

from database import get_db
from models.reservation import Reservation, Avis, StatutReservation as S
from models.residence import Residence
from models.user import User
from routers.auth import get_current_active_user
from services.notifications import notifier
from services.audit import journaliser
from services import sejours

router = APIRouter()

STATUTS_ACTIFS = [S.en_attente, S.confirmee]
MAX_NUITS = 365


class ReservationCreate(BaseModel):
    residence_id: int
    date_debut: datetime
    date_fin: datetime
    nb_personnes: int = Field(1, ge=1, le=100)
    message: Optional[str] = Field(None, max_length=2000)

    @model_validator(mode="after")
    def dates_coherentes(self):
        debut = self.date_debut.replace(tzinfo=None)
        fin = self.date_fin.replace(tzinfo=None)
        if fin <= debut:
            raise ValueError("La date de départ doit suivre la date d'arrivée")
        if (fin - debut).days > MAX_NUITS:
            raise ValueError(f"Séjour limité à {MAX_NUITS} nuits")
        if debut.date() < datetime.now().date():
            raise ValueError("La date d'arrivée est déjà passée")
        self.date_debut, self.date_fin = debut, fin
        return self


def resa_to_dict(r):
    return {
        "id": r.id, "usager_id": r.usager_id, "residence_id": r.residence_id,
        "date_debut": str(r.date_debut), "date_fin": str(r.date_fin),
        "nb_personnes": r.nb_personnes, "prix_total": r.prix_total,
        "montant": r.prix_total,  # nom lu par l'application Flutter
        "devise": r.devise or "XOF",
        "statut": r.statut, "message": r.message,
        "note": r.note, "commentaire": r.commentaire,
        "detail_prix": r.detail_prix,
        "montant_remboursable": float(r.montant_remboursable) if r.montant_remboursable is not None else None,
        "created_at": str(r.created_at) if r.created_at else None,
    }


def _avec_titre(db: Session, resas):
    ids = {r.residence_id for r in resas}
    titres = {x.id: x.titre for x in db.query(Residence).filter(Residence.id.in_(ids)).all()} if ids else {}
    out = []
    for r in resas:
        d = resa_to_dict(r)
        d["residence_titre"] = titres.get(r.residence_id, "")
        out.append(d)
    return out


@router.post("/")
def create_reservation(
    data: ReservationCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    # Verrou sur la résidence : deux demandes simultanées sont traitées l'une après l'autre.
    res = db.query(Residence).filter(Residence.id == data.residence_id).with_for_update().first()
    if not res or res.archived_at is not None:
        raise HTTPException(404, "Résidence introuvable")
    if not res.disponible:
        raise HTTPException(400, "Cette résidence n'est pas disponible")
    if res.proprietaire_id == current_user.id:
        raise HTTPException(400, "Vous ne pouvez pas réserver votre propre résidence")
    # Prix calculé ici seulement (nuits, réduction semaine / mois, frais de ménage), séjour minimum,
    # capacité ; dates libres = ni réservées, ni bloquées par l'hôte, ni prises sur une autre plateforme.
    detail = sejours.devis(res, data.date_debut, data.date_fin, data.nb_personnes)
    if not sejours.libre(db, res.id, data.date_debut, data.date_fin):
        raise HTTPException(400, "Ces dates ne sont plus disponibles")
    prix_total = Decimal(str(detail["total"]))
    instantanee = bool(res.reservation_instantanee)

    r = Reservation(
        usager_id=current_user.id,
        residence_id=data.residence_id,
        date_debut=data.date_debut,
        date_fin=data.date_fin,
        nb_personnes=data.nb_personnes,
        prix_total=prix_total,
        devise=res.devise or "XOF",
        statut=S.confirmee if instantanee else S.en_attente,
        message=data.message,
        detail_prix=detail,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    periode = f"{res.titre}, du {data.date_debut:%d/%m/%Y} au {data.date_fin:%d/%m/%Y}"
    donnees = {"reservation_id": r.id, "residence_id": res.id}
    if instantanee:
        notifier(db, res.proprietaire_id, "nouvelle_reservation", "Nouvelle réservation (instantanée)",
                 f"{current_user.prenom} {current_user.nom} — {periode}", action="reservation", donnees=donnees)
        notifier(db, current_user.id, "reservation_confirmee", "Réservation confirmée", periode, action="reservation", donnees=donnees)
    else:
        notifier(db, res.proprietaire_id, "nouvelle_reservation", "Nouvelle demande de réservation",
                 f"{current_user.prenom} {current_user.nom} — {periode}", action="reservation", donnees=donnees)
    d = resa_to_dict(r)
    d["residence_titre"] = res.titre
    return d


@router.get("/mes-reservations")
def mes_reservations(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    resas = db.query(Reservation).filter(Reservation.usager_id == current_user.id)\
        .order_by(Reservation.created_at.desc()).all()
    return _avec_titre(db, resas)


@router.get("/mes-demandes")
def mes_demandes(current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Réservations reçues sur les résidences du propriétaire (même contenu que /proprietaire)."""
    return get_reservations_proprietaire(current_user, db)


# (acteur, statut actuel) → statuts autorisés
TRANSITIONS = {
    ("proprietaire", S.en_attente): {S.confirmee, S.refusee},
    ("proprietaire", S.confirmee): {S.annulee, S.terminee},
    ("locataire", S.en_attente): {S.annulee},
    ("locataire", S.confirmee): {S.annulee},
}


def _changer_statut(db: Session, r: Reservation, statut: str, current_user: User) -> Reservation:
    res = db.query(Residence).filter(Residence.id == r.residence_id).first()
    if current_user.role == "admin":
        acteur = "admin"
    elif res and res.proprietaire_id == current_user.id:
        acteur = "proprietaire"
    elif r.usager_id == current_user.id:
        acteur = "locataire"
    else:
        raise HTTPException(403, "Non autorisé")
    if statut not in (S.confirmee, S.annulee, S.refusee, S.terminee):
        raise HTTPException(400, "Statut invalide")
    if acteur == "admin":
        autorises = TRANSITIONS.get(("proprietaire", r.statut), set()) | TRANSITIONS.get(("locataire", r.statut), set())
    else:
        autorises = TRANSITIONS.get((acteur, r.statut), set())
    if statut not in autorises:
        raise HTTPException(400, f"Impossible de passer une réservation « {r.statut} » à « {statut} »")
    maintenant = datetime.now()
    if statut == S.terminee and r.date_fin > maintenant:
        raise HTTPException(400, "Le séjour n'est pas encore terminé")
    if acteur == "locataire" and statut == S.annulee and r.date_debut <= maintenant:
        raise HTTPException(400, "Le séjour a déjà commencé : contactez le propriétaire")
    if statut == S.confirmee and not sejours.libre(db, r.residence_id, r.date_debut, r.date_fin, sauf_reservation=r.id):
        raise HTTPException(400, "Ces dates ne sont plus disponibles (réservées ou bloquées entre-temps)")
    ancien = r.statut
    r.statut = statut
    if statut == S.annulee:
        r.montant_remboursable = sejours.remboursable(r, res, par_hote=acteur != "locataire") if ancien == S.confirmee else Decimal(r.prix_total or 0)
    db.commit()
    db.refresh(r)
    journaliser(db, current_user, "reservation.statut", "reservation", r.id, {"avant": ancien, "apres": statut, "acteur": acteur})
    titre = res.titre if res else "votre résidence"
    libelles = {S.confirmee: "Réservation confirmée", S.refusee: "Réservation refusée",
                S.annulee: "Réservation annulée", S.terminee: "Séjour terminé"}
    donnees = {"reservation_id": r.id, "residence_id": r.residence_id}
    if acteur == "locataire":
        notifier(db, res.proprietaire_id if res else None, "reservation_annulee", "Réservation annulée par le client",
                 f"{titre}, du {r.date_debut:%d/%m/%Y} au {r.date_fin:%d/%m/%Y}", action="reservation", donnees=donnees)
    else:
        texte = f"{titre}, du {r.date_debut:%d/%m/%Y} au {r.date_fin:%d/%m/%Y}"
        if statut == S.terminee:
            texte += " — vous pouvez maintenant laisser un avis"
        notifier(db, r.usager_id, f"reservation_{statut}", libelles[statut], texte, action="reservation", donnees=donnees)
    return r


@router.put("/{resa_id}/statut")
def update_statut(
    resa_id: int, statut: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    r = db.query(Reservation).filter(Reservation.id == resa_id).with_for_update().first()
    if not r:
        raise HTTPException(404, "Réservation introuvable")
    return resa_to_dict(_changer_statut(db, r, statut, current_user))


@router.get("/{resa_id}/annulation")
def apercu_annulation(resa_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Ce que l'annulation rembourserait MAINTENANT, selon les conditions de l'hôte (à afficher avant de confirmer)."""
    r = db.query(Reservation).filter(Reservation.id == resa_id).first()
    if not r:
        raise HTTPException(404, "Réservation introuvable")
    res = db.query(Residence).filter(Residence.id == r.residence_id).first()
    par_hote = bool(res and res.proprietaire_id == current_user.id)
    if r.usager_id != current_user.id and not par_hote and current_user.role != "admin":
        raise HTTPException(403, "Non autorisé")
    politique = (res.politique_annulation if res else None) or "moderee"
    montant = sejours.remboursable(r, res, par_hote) if r.statut == S.confirmee else Decimal(r.prix_total or 0)
    return {"politique": politique, "conditions": sejours.POLITIQUES.get(politique, ""),
            "montant_total": float(r.prix_total or 0), "montant_remboursable": float(montant),
            "devise": r.devise or "XOF", "par_hote": par_hote}


@router.post("/{resa_id}/annuler")
def annuler(resa_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Annulation par le locataire (avant l'arrivée) ou le propriétaire."""
    r = db.query(Reservation).filter(Reservation.id == resa_id).with_for_update().first()
    if not r:
        raise HTTPException(404, "Réservation introuvable")
    return resa_to_dict(_changer_statut(db, r, S.annulee, current_user))


# ══ AVIS ══
class AvisCreate(BaseModel):
    note: float = Field(..., ge=1, le=5)
    texte: str = Field(..., min_length=1, max_length=3000)
    sous_notes: Optional[dict] = None
    reservation_id: Optional[int] = None


def _recalculer_note(db: Session, residence_id: int):
    tous = db.query(Avis).filter(Avis.residence_id == residence_id, Avis.publie.is_(True)).all()
    r = db.query(Residence).filter(Residence.id == residence_id).first()
    if r:
        r.nb_avis = len(tous)
        r.note_moyenne = round(sum(a.note for a in tous) / len(tous), 2) if tous else 0.0


def avis_to_dict(a: Avis) -> dict:
    u = a.user
    return {
        "id": a.id, "user_id": a.user_id,
        "auteur": f"{u.prenom} {u.nom[:1]}." if u else "Anonyme",
        "initiales": (u.prenom[:1] + u.nom[:1]).upper() if u else "??",
        "date": a.created_at.isoformat() if a.created_at else None,
        "note": a.note, "texte": a.texte,
        "commentaire": a.texte,  # nom lu par l'application Flutter
        "verifie": a.verifie, "sous_notes": a.sous_notes or {}, "reponse": a.reponse,
    }


def lister_avis(residence_id: int, db: Session):
    avis = db.query(Avis).filter(Avis.residence_id == residence_id, Avis.publie.is_(True))\
        .order_by(Avis.created_at.desc()).all()
    return [avis_to_dict(a) for a in avis]


def publier_avis(residence_id: int, data: AvisCreate, current_user: User, db: Session):
    """Un avis exige un séjour terminé de l'auteur dans cette résidence, sans avis existant."""
    q = db.query(Reservation).filter(
        Reservation.residence_id == residence_id,
        Reservation.usager_id == current_user.id,
        Reservation.statut == S.terminee,
    )
    if data.reservation_id:
        q = q.filter(Reservation.id == data.reservation_id)
    deja = {a.reservation_id for a in db.query(Avis).filter(Avis.user_id == current_user.id,
                                                             Avis.residence_id == residence_id).all()}
    sejour = next((r for r in q.order_by(Reservation.date_fin.desc()).all() if r.id not in deja), None)
    if not sejour:
        raise HTTPException(400, "Seul un séjour terminé, sans avis, permet de publier un avis")
    avis = Avis(residence_id=residence_id, user_id=current_user.id, reservation_id=sejour.id,
                note=data.note, texte=data.texte.strip(), sous_notes=data.sous_notes or {},
                verifie=True, publie=True)
    db.add(avis)
    sejour.note, sejour.commentaire = int(round(data.note)), data.texte.strip()
    db.flush()
    _recalculer_note(db, residence_id)
    db.commit()
    res = db.query(Residence).filter(Residence.id == residence_id).first()
    if res:
        notifier(db, res.proprietaire_id, "nouvel_avis", "Nouvel avis",
                 f"{current_user.prenom} a noté « {res.titre} » {data.note:g}/5",
                 action="residence", donnees={"residence_id": residence_id})
    return {"message": "Avis publié", "verifie": True, "id": avis.id}


@router.post("/{resa_id}/avis")
def laisser_avis(
    resa_id: int, note: int, commentaire: Optional[str] = None,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Ancienne route (avis sur une réservation) : enregistre désormais dans la table `avis`."""
    r = db.query(Reservation).filter(Reservation.id == resa_id, Reservation.usager_id == current_user.id).first()
    if not r:
        raise HTTPException(404, "Réservation introuvable")
    if r.statut != S.terminee:
        raise HTTPException(400, "Vous ne pouvez évaluer qu'un séjour terminé")
    res = publier_avis(r.residence_id, AvisCreate(note=note, texte=commentaire or "—", reservation_id=r.id), current_user, db)
    return {**res, "note": note}


@router.get("/residences/{residence_id}/avis")
def get_avis(residence_id: int, db: Session = Depends(get_db)):
    return lister_avis(residence_id, db)


@router.post("/residences/{residence_id}/avis")
def create_avis(residence_id: int, data: AvisCreate,
                current_user=Depends(get_current_active_user), db: Session = Depends(get_db)):
    return publier_avis(residence_id, data, current_user, db)


class ReponseAvis(BaseModel):
    texte: str = Field(..., min_length=2, max_length=2000)


@router.post("/avis/{avis_id}/reponse")
def repondre_avis(avis_id: int, data: ReponseAvis, current_user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    """L'hôte répond publiquement à un avis (une réponse, modifiable)."""
    a = db.query(Avis).filter(Avis.id == avis_id).first()
    if not a:
        raise HTTPException(404, "Avis introuvable")
    res = db.query(Residence).filter(Residence.id == a.residence_id).first()
    if not res or res.proprietaire_id != current_user.id:
        raise HTTPException(403, "Seul l'hôte de ce logement peut répondre")
    a.reponse = {"auteur": f"{current_user.prenom} {current_user.nom[:1]}.", "texte": data.texte.strip(),
                 "date": datetime.now().isoformat()}
    db.commit()
    notifier(db, a.user_id, "avis_reponse", "L'hôte a répondu à votre avis", res.titre, action="residence",
             donnees={"residence_id": res.id})
    return avis_to_dict(a)


@router.delete("/avis/{avis_id}")
def supprimer_avis(avis_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """L'auteur retire son avis (ou un administrateur) ; la note de la résidence est recalculée."""
    a = db.query(Avis).filter(Avis.id == avis_id).first()
    if not a:
        raise HTTPException(404, "Avis introuvable")
    if a.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(403, "Seul l'auteur peut retirer son avis")
    residence_id = a.residence_id
    db.delete(a)
    db.flush()
    _recalculer_note(db, residence_id)
    db.commit()
    journaliser(db, current_user, "avis.supprime", "residence", residence_id, {"avis_id": avis_id})
    return {"message": "Avis supprimé"}


@router.get("/proprietaire")
def get_reservations_proprietaire(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    mes_residences = db.query(Residence).filter(Residence.proprietaire_id == current_user.id).all()
    ids = [r.id for r in mes_residences]
    if not ids:
        return []
    reservations = db.query(Reservation).filter(Reservation.residence_id.in_(ids))\
        .order_by(Reservation.created_at.desc()).all()
    titres = {r.id: r.titre for r in mes_residences}
    usagers = {u.id: u for u in db.query(User).filter(User.id.in_({r.usager_id for r in reservations})).all()}
    result = []
    for r in reservations:
        d = resa_to_dict(r)
        u = usagers.get(r.usager_id)
        d["residence_titre"] = titres.get(r.residence_id, "")
        d["usager_nom"] = f"{u.prenom} {u.nom}" if u else ""
        d["nb_nuits"] = max(1, (r.date_fin - r.date_debut).days) if r.date_fin and r.date_debut else 1
        result.append(d)
    return result
