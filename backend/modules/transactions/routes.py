"""
API des transactions collaboratives : /api/transactions

Offres et contre-offres (négociation) → dossier de transaction : participants avec rôles,
étapes validées par le rôle responsable, documents privés à visibilité par rôle, tâches,
fil de discussion, historique. Chaque participant ne voit que ce que son rôle autorise.
"""
from datetime import date, datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import get_db
from models.audit import JournalAudit
from models.user import User
from modules.biens.models import Bien
from modules.biens.routes import peut_modifier as peut_gerer_bien, PUBLIES
from modules.commun import Montant
from modules.organisations.acces import exiger
from modules.transactions.models import (Offre, ModeleWorkflow, Transaction, EtapeTransaction, Participant,
                                         DocumentTransaction, TacheTransaction, MessageTransaction,
                                         ROLES_PARTICIPANT, COORDINATEURS, ETAPES_VENTE, TYPES_DOCUMENT_TX)
from routers.auth import get_current_active_user
from services import stockage
from services.audit import journaliser
from services.devises import verifier_devise
from services.notifications import notifier

router = APIRouter()


# ══════════════════ OFFRES ET NÉGOCIATION ══════════════════
class OffreIn(BaseModel):
    bien_id: int
    montant: Montant = Field(..., gt=0)
    devise: str = "XOF"
    financement: Optional[str] = None
    conditions: Optional[str] = Field(None, max_length=5000)
    valable_jusqu_au: Optional[date] = None

    @field_validator("financement")
    @classmethod
    def _f(cls, v):
        if v and v not in ("comptant", "credit", "mixte"):
            raise ValueError("financement : comptant, credit, mixte")
        return v


class OffreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    bien_id: int
    auteur_id: int
    acheteur_id: int
    parent_id: Optional[int] = None
    cote: str
    montant: Montant
    devise: str
    financement: Optional[str] = None
    conditions: Optional[str] = None
    valable_jusqu_au: Optional[date] = None
    statut: str
    created_at: Optional[datetime] = None


def _expirer(db: Session, o: Offre):
    if o.statut in ("soumise", "contre_offre") and o.valable_jusqu_au and o.valable_jusqu_au < date.today():
        o.statut = "expiree"
        db.commit()
    return o


def _notifier_cote_vendeur(db: Session, b: Bien, titre: str, texte: str, donnees: dict):
    destinataires = set()
    if b.proprietaire_user_id:
        destinataires.add(b.proprietaire_user_id)
    if b.organisation_id:
        from modules.organisations.models import MembreOrganisation
        destinataires |= {m.user_id for m in db.query(MembreOrganisation).filter(
            MembreOrganisation.organisation_id == b.organisation_id, MembreOrganisation.actif.is_(True),
            MembreOrganisation.role.in_(("responsable", "administrateur", "agent"))).all()}
    for uid in destinataires:
        notifier(db, uid, "offre", titre, texte, action="transaction", donnees=donnees)


@router.post("/offres", response_model=OffreOut)
def faire_offre(data: OffreIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    b = db.query(Bien).filter(Bien.id == data.bien_id, Bien.archived_at.is_(None)).first()
    if not b or b.statut not in PUBLIES:
        raise HTTPException(404, "Bien introuvable ou non disponible")
    if b.mode == "location_saisonniere":
        raise HTTPException(400, "Les séjours se réservent, ils ne font pas l'objet d'une offre")
    if peut_gerer_bien(db, user, b):
        raise HTTPException(400, "Vous gérez ce bien : vous ne pouvez pas y faire une offre")
    if data.valable_jusqu_au and data.valable_jusqu_au < date.today():
        raise HTTPException(400, "Date de validité déjà passée")
    en_cours = db.query(Offre).filter(Offre.bien_id == b.id, Offre.acheteur_id == user.id,
                                      Offre.statut.in_(("soumise", "contre_offre"))).first()
    if en_cours:
        raise HTTPException(400, "Une négociation est déjà en cours avec vous sur ce bien")
    o = Offre(**{**data.model_dump(), "devise": verifier_devise(data.devise)}, auteur_id=user.id, acheteur_id=user.id,
              cote="acheteur", statut="soumise")
    db.add(o)
    db.commit()
    db.refresh(o)
    journaliser(db, user, "offre.soumise", "offre", o.id, {"bien_id": b.id, "montant": str(o.montant)}, request)
    _notifier_cote_vendeur(db, b, "Nouvelle offre", f"{data.montant:,.0f} {o.devise} pour « {b.titre} »".replace(",", " "),
                           {"offre_id": o.id, "bien_id": b.id})
    return o


@router.get("/offres", response_model=List[OffreOut])
def lister_offres(bien_id: Optional[int] = None, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Avec bien_id : toutes les offres du bien (réservé au vendeur / à l'agence). Sinon : mes négociations."""
    if bien_id:
        b = db.query(Bien).filter(Bien.id == bien_id).first()
        if not b or not peut_gerer_bien(db, user, b):
            raise HTTPException(403, "Réservé au propriétaire et à l'agence du bien")
        offres = db.query(Offre).filter(Offre.bien_id == bien_id).order_by(Offre.id).all()
    else:
        offres = db.query(Offre).filter(Offre.acheteur_id == user.id).order_by(Offre.id).all()
    return [_expirer(db, o) for o in offres]


class Reponse(BaseModel):
    action: str                                   # accepter | refuser | contre_offre
    montant: Optional[Montant] = Field(None, gt=0)
    conditions: Optional[str] = Field(None, max_length=5000)
    valable_jusqu_au: Optional[date] = None


@router.post("/offres/{offre_id}/repondre", response_model=OffreOut)
def repondre(offre_id: int, data: Reponse, request: Request, user: User = Depends(get_current_active_user),
             db: Session = Depends(get_db)):
    """Le côté qui REÇOIT la dernière proposition l'accepte, la refuse ou fait une contre-offre."""
    o = db.query(Offre).filter(Offre.id == offre_id).with_for_update().first()
    if not o:
        raise HTTPException(404, "Offre introuvable")
    _expirer(db, o)
    if o.statut not in ("soumise", "contre_offre"):
        raise HTTPException(400, f"Cette proposition est {o.statut}")
    b = db.query(Bien).filter(Bien.id == o.bien_id).first()
    cote_vendeur = peut_gerer_bien(db, user, b)
    if o.cote == "acheteur" and not cote_vendeur:
        raise HTTPException(403, "Seul le vendeur ou son agence répond à cette offre")
    if o.cote == "vendeur" and user.id != o.acheteur_id:
        raise HTTPException(403, "Seul l'acheteur répond à cette contre-offre")
    if data.action not in ("accepter", "refuser", "contre_offre"):
        raise HTTPException(400, "action : accepter, refuser, contre_offre")
    o.repondu_par, o.repondu_le = user.id, datetime.now(timezone.utc)
    if data.action == "contre_offre":
        if not data.montant:
            raise HTTPException(400, "Montant de la contre-offre requis")
        o.statut = "refusee"
        nouvelle = Offre(bien_id=o.bien_id, auteur_id=user.id, acheteur_id=o.acheteur_id, parent_id=o.id,
                         cote="vendeur" if o.cote == "acheteur" else "acheteur", montant=data.montant, devise=o.devise,
                         financement=o.financement, conditions=data.conditions or o.conditions,
                         valable_jusqu_au=data.valable_jusqu_au, statut="contre_offre")
        db.add(nouvelle)
        db.commit()
        db.refresh(nouvelle)
        journaliser(db, user, "offre.contre_offre", "offre", nouvelle.id, {"parent": o.id, "montant": str(data.montant)}, request)
        if nouvelle.cote == "vendeur":
            notifier(db, o.acheteur_id, "offre", "Contre-offre reçue", f"« {b.titre} » : {data.montant:,.0f} {o.devise}".replace(",", " "),
                     action="transaction", donnees={"offre_id": nouvelle.id})
        else:
            _notifier_cote_vendeur(db, b, "Contre-offre de l'acheteur", f"« {b.titre} »", {"offre_id": nouvelle.id})
        return nouvelle
    o.statut = "acceptee" if data.action == "accepter" else "refusee"
    if o.statut == "acceptee":
        # Les autres négociations sur ce bien restent ouvertes mais le bien passe « sous offre ».
        b.statut = "sous_offre"
    db.commit()
    db.refresh(o)
    journaliser(db, user, f"offre.{o.statut}", "offre", o.id, None, request)
    if o.cote == "acheteur":
        notifier(db, o.acheteur_id, "offre", f"Offre {'acceptée' if o.statut == 'acceptee' else 'refusée'}",
                 f"« {b.titre} »", action="transaction", donnees={"offre_id": o.id})
    else:
        _notifier_cote_vendeur(db, b, f"Contre-offre {'acceptée' if o.statut == 'acceptee' else 'refusée'} par l'acheteur",
                               f"« {b.titre} »", {"offre_id": o.id})
    return o


@router.post("/offres/{offre_id}/retirer", response_model=OffreOut)
def retirer(offre_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    o = db.query(Offre).filter(Offre.id == offre_id).first()
    if not o or o.auteur_id != user.id:
        raise HTTPException(404, "Offre introuvable")
    if o.statut not in ("soumise", "contre_offre"):
        raise HTTPException(400, f"Cette proposition est {o.statut}")
    o.statut = "retiree"
    db.commit()
    db.refresh(o)
    return o


# ══════════════════ MODÈLES DE DÉROULÉ ══════════════════
class EtapeModele(BaseModel):
    code: str = Field(..., pattern=r"^[a-z0-9_]{2,50}$")
    libelle: str = Field(..., min_length=2, max_length=200)
    validateur: str
    documents_requis: Optional[List[str]] = None
    facultative: bool = False

    @field_validator("validateur")
    @classmethod
    def _v(cls, v):
        if v not in ROLES_PARTICIPANT or v == "observateur":
            raise ValueError("validateur : acheteur, vendeur, agence, notaire, geometre, expert, banque")
        return v


class ModeleIn(BaseModel):
    organisation_id: int
    nom: str = Field(..., min_length=2, max_length=200)
    type_operation: str = "vente"
    etapes: List[EtapeModele] = Field(..., min_length=1, max_length=40)


@router.get("/modeles")
def modeles(organisation_id: Optional[int] = None, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    q = db.query(ModeleWorkflow).filter(ModeleWorkflow.actif.is_(True))
    if organisation_id:
        exiger(db, user, organisation_id)
        q = q.filter(ModeleWorkflow.organisation_id == organisation_id)
    else:
        q = q.filter(ModeleWorkflow.organisation_id.is_(None))
    defaut = [{"id": None, "nom": "Vente (déroulé REZI par défaut)", "type_operation": "vente", "etapes": ETAPES_VENTE}]
    return defaut + [{"id": m.id, "nom": m.nom, "type_operation": m.type_operation, "etapes": m.etapes} for m in q.all()]


@router.post("/modeles")
def creer_modele(data: ModeleIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    exiger(db, user, data.organisation_id, roles=("responsable", "administrateur"))
    codes = [e.code for e in data.etapes]
    if len(set(codes)) != len(codes):
        raise HTTPException(400, "Chaque étape doit avoir un code unique")
    m = ModeleWorkflow(organisation_id=data.organisation_id, nom=data.nom, type_operation=data.type_operation,
                       etapes=[e.model_dump() for e in data.etapes])
    db.add(m)
    db.commit()
    return {"id": m.id, "nom": m.nom, "etapes": m.etapes}


# ══════════════════ DOSSIERS DE TRANSACTION ══════════════════
class TransactionIn(BaseModel):
    offre_id: Optional[int] = None          # offre acceptée (cas normal)
    bien_id: Optional[int] = None           # ou création directe (accord conclu hors plateforme)
    acheteur_email: Optional[EmailStr] = None
    montant: Optional[Montant] = Field(None, gt=0)
    modele_id: Optional[int] = None


def _participant(db: Session, tx_id: int, user) -> List[Participant]:
    return db.query(Participant).filter(Participant.transaction_id == tx_id, Participant.user_id == user.id,
                                        Participant.actif.is_(True)).all()


def _acces(db: Session, tx_id: int, user):
    """(transaction, rôles de l'utilisateur). Admin REZI : lecture (rôle « plateforme »)."""
    tx = db.query(Transaction).filter(Transaction.id == tx_id).first()
    if not tx:
        raise HTTPException(404, "Dossier introuvable")
    roles = {p.role for p in _participant(db, tx_id, user)}
    if not roles:
        if user.role == "admin":
            return tx, {"plateforme"}
        raise HTTPException(404, "Dossier introuvable")
    return tx, roles


def _ecriture(db, tx_id, user):
    tx, roles = _acces(db, tx_id, user)
    if roles == {"plateforme"} or roles == {"observateur"}:
        raise HTTPException(403, "Accès en lecture seule")
    if tx.statut != "en_cours":
        raise HTTPException(400, f"Dossier {tx.statut}")
    return tx, roles


def _message_systeme(db: Session, tx: Transaction, texte: str):
    db.add(MessageTransaction(transaction_id=tx.id, contenu=texte, systeme=True))


def _notifier_participants(db: Session, tx: Transaction, titre: str, texte: str, sauf: int = None):
    for uid in {p.user_id for p in db.query(Participant).filter(Participant.transaction_id == tx.id, Participant.actif.is_(True)).all()}:
        if uid != sauf:
            notifier(db, uid, "transaction", titre, f"{tx.reference} — {texte}", action="transaction",
                     donnees={"transaction_id": tx.id})


def _ajouter_participant(db, tx, user_id, role, invite_par, organisation_id=None):
    if not db.query(Participant).filter(Participant.transaction_id == tx.id, Participant.user_id == user_id,
                                        Participant.role == role).first():
        db.add(Participant(transaction_id=tx.id, user_id=user_id, role=role, invite_par=invite_par,
                           organisation_id=organisation_id,
                           acces_confidentiel=role in ("acheteur", "vendeur", "agence", "notaire", "banque")))


@router.post("/")
def ouvrir_dossier(data: TransactionIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Ouvert par le vendeur ou l'agence du bien, à partir d'une offre acceptée (ou d'un accord direct)."""
    offre = None
    if data.offre_id:
        offre = db.query(Offre).filter(Offre.id == data.offre_id).first()
        if not offre or offre.statut != "acceptee":
            raise HTTPException(400, "Seule une offre acceptée ouvre un dossier")
        if db.query(Transaction).filter(Transaction.offre_id == offre.id).first():
            raise HTTPException(400, "Un dossier existe déjà pour cette offre")
        bien_id, acheteur_id, montant, devise = offre.bien_id, offre.acheteur_id, offre.montant, offre.devise
    else:
        if not (data.bien_id and data.acheteur_email and data.montant):
            raise HTTPException(400, "offre_id, ou bien_id + acheteur_email + montant")
        acheteur = db.query(User).filter(User.email == data.acheteur_email.lower(), User.is_active.is_(True)).first()
        if not acheteur:
            raise HTTPException(404, "L'acheteur doit avoir un compte REZI")
        bien_id, acheteur_id, montant = data.bien_id, acheteur.id, data.montant
        devise = None
    b = db.query(Bien).filter(Bien.id == bien_id).first()
    if not b or not peut_gerer_bien(db, user, b):
        raise HTTPException(403, "Réservé au vendeur et à l'agence du bien")
    if db.query(Transaction).filter(Transaction.bien_id == b.id, Transaction.statut == "en_cours").first():
        raise HTTPException(400, "Une transaction est déjà en cours sur ce bien")
    etapes = ETAPES_VENTE
    if data.modele_id:
        m = db.query(ModeleWorkflow).filter(ModeleWorkflow.id == data.modele_id, ModeleWorkflow.actif.is_(True)).first()
        if not m or (m.organisation_id and m.organisation_id != b.organisation_id):
            raise HTTPException(400, "Modèle de déroulé inconnu pour ce bien")
        etapes = m.etapes
    n = db.execute(text("SELECT nextval('transactions_reference_seq')")).scalar()
    tx = Transaction(reference=f"TX-{date.today():%Y}-{n:06d}", bien_id=b.id, offre_id=offre.id if offre else None,
                     organisation_id=b.organisation_id, modele_id=data.modele_id, type_operation="vente",
                     montant=montant, devise=devise or b.devise, cree_par=user.id)
    db.add(tx)
    db.flush()
    for i, e in enumerate(etapes):
        db.add(EtapeTransaction(transaction_id=tx.id, ordre=i, code=e["code"], libelle=e["libelle"],
                                validateur=e["validateur"], documents_requis=e.get("documents_requis"),
                                facultative=bool(e.get("facultative")), statut="a_venir"))
    db.flush()
    # Les étapes déjà franchies par l'offre acceptée sont validées d'office
    deja = {"prise_contact", "interet", "offre", "negociation", "accord_principe"} if offre else set()
    liste = db.query(EtapeTransaction).filter(EtapeTransaction.transaction_id == tx.id).order_by(EtapeTransaction.ordre).all()
    for et in liste:
        if et.code in deja:
            et.statut, et.validee_le, et.commentaire = "validee", datetime.now(timezone.utc), "Validée par l'offre acceptée"
    premiere = next((et for et in liste if et.statut == "a_venir"), None)
    if premiere:
        premiere.statut = "en_cours"
    _ajouter_participant(db, tx, acheteur_id, "acheteur", user.id)
    if b.proprietaire_user_id:
        _ajouter_participant(db, tx, b.proprietaire_user_id, "vendeur", user.id)
    if b.organisation_id and user.id != b.proprietaire_user_id:
        _ajouter_participant(db, tx, user.id, "agence", user.id, b.organisation_id)
    elif user.id != b.proprietaire_user_id:
        _ajouter_participant(db, tx, user.id, "vendeur", user.id)
    b.statut = "en_transaction"
    _message_systeme(db, tx, f"Dossier {tx.reference} ouvert pour « {b.titre} ».")
    db.commit()
    journaliser(db, user, "transaction.ouverte", "transaction", tx.id, {"reference": tx.reference, "bien_id": b.id}, request)
    _notifier_participants(db, tx, "Dossier de transaction ouvert", b.titre, sauf=user.id)
    return dossier(tx.id, user, db)


@router.get("/")
def mes_dossiers(user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    ids = {p.transaction_id for p in db.query(Participant).filter(Participant.user_id == user.id, Participant.actif.is_(True)).all()}
    txs = db.query(Transaction).filter(Transaction.id.in_(ids)).order_by(Transaction.id.desc()).all() if ids else []
    return [{"id": t.id, "reference": t.reference, "bien_id": t.bien_id, "statut": t.statut,
             "progression_pct": _progression(db, t.id),
             "mes_roles": sorted({p.role for p in _participant(db, t.id, user)})} for t in txs]


def _progression(db, tx_id):
    etapes = db.query(EtapeTransaction).filter(EtapeTransaction.transaction_id == tx_id).all()
    utiles = [e for e in etapes if e.statut != "sautee"]
    return round(100 * sum(1 for e in utiles if e.statut == "validee") / len(utiles)) if utiles else 0


def _docs_visibles(db, tx_id, roles):
    docs = db.query(DocumentTransaction).filter(DocumentTransaction.transaction_id == tx_id).order_by(DocumentTransaction.id).all()
    if "plateforme" in roles:
        return [d for d in docs if not d.roles_autorises]
    return [d for d in docs if not d.roles_autorises or roles & set(d.roles_autorises)]


@router.get("/{tx_id}")
def dossier(tx_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tx, roles = _acces(db, tx_id, user)
    b = db.query(Bien).filter(Bien.id == tx.bien_id).first()
    etapes = db.query(EtapeTransaction).filter(EtapeTransaction.transaction_id == tx.id).order_by(EtapeTransaction.ordre).all()
    participants = db.query(Participant).filter(Participant.transaction_id == tx.id, Participant.actif.is_(True)).all()
    users = {u.id: u for u in db.query(User).filter(User.id.in_({p.user_id for p in participants})).all()}
    taches = db.query(TacheTransaction).filter(TacheTransaction.transaction_id == tx.id).order_by(TacheTransaction.id).all()
    return {
        "id": tx.id, "reference": tx.reference, "statut": tx.statut, "montant": float(tx.montant) if tx.montant is not None else None,
        "devise": tx.devise, "bien": {"id": b.id, "reference": b.reference, "titre": b.titre} if b else None,
        "mes_roles": sorted(roles), "progression_pct": _progression(db, tx.id),
        "etapes": [{"id": e.id, "ordre": e.ordre, "code": e.code, "libelle": e.libelle, "validateur": e.validateur,
                    "documents_requis": e.documents_requis or [], "facultative": e.facultative, "statut": e.statut,
                    "echeance": e.echeance, "validee_le": e.validee_le, "commentaire": e.commentaire,
                    "je_peux_valider": e.statut == "en_cours" and e.validateur in roles} for e in etapes],
        "participants": [{"id": p.id, "role": p.role, "user_id": p.user_id,
                          "nom": f"{users[p.user_id].prenom} {users[p.user_id].nom}" if p.user_id in users else "",
                          "organisation_id": p.organisation_id} for p in participants],
        "documents": [{"id": d.id, "type": d.type, "nom": d.nom, "etape_code": d.etape_code, "taille": d.taille,
                       "roles_autorises": d.roles_autorises or [], "created_at": d.created_at} for d in _docs_visibles(db, tx.id, roles)],
        "taches": [{"id": t.id, "titre": t.titre, "etape_code": t.etape_code, "role_assigne": t.role_assigne,
                    "user_assigne": t.user_assigne, "echeance": t.echeance, "statut": t.statut} for t in taches],
    }


class InvitationIn(BaseModel):
    email: EmailStr
    role: str
    organisation_id: Optional[int] = None


@router.post("/{tx_id}/participants")
def inviter(tx_id: int, data: InvitationIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tx, roles = _ecriture(db, tx_id, user)
    if not roles & set(COORDINATEURS):
        raise HTTPException(403, "Seuls le vendeur et l'agence invitent des intervenants")
    if data.role not in ROLES_PARTICIPANT or data.role in ("acheteur", "vendeur"):
        raise HTTPException(400, "Rôle : agence, notaire, geometre, expert, banque, observateur")
    cible = db.query(User).filter(User.email == data.email.lower(), User.is_active.is_(True)).first()
    if not cible:
        raise HTTPException(404, "L'intervenant doit avoir un compte REZI")
    _ajouter_participant(db, tx, cible.id, data.role, user.id, data.organisation_id)
    _message_systeme(db, tx, f"{cible.prenom} {cible.nom} rejoint le dossier ({data.role}).")
    db.commit()
    journaliser(db, user, "transaction.participant_ajoute", "transaction", tx.id, {"user_id": cible.id, "role": data.role}, request)
    notifier(db, cible.id, "transaction", "Vous êtes invité sur un dossier", f"{tx.reference} — rôle : {data.role}",
             action="transaction", donnees={"transaction_id": tx.id})
    return dossier(tx.id, user, db)


class ValidationIn(BaseModel):
    commentaire: Optional[str] = Field(None, max_length=5000)
    sauter: bool = False      # étape facultative non nécessaire (ex. achat comptant : pas de banque)


@router.post("/{tx_id}/etapes/{code}/valider")
def valider_etape(tx_id: int, code: str, data: ValidationIn, request: Request,
                  user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tx, roles = _ecriture(db, tx_id, user)
    e = db.query(EtapeTransaction).filter(EtapeTransaction.transaction_id == tx.id, EtapeTransaction.code == code).with_for_update().first()
    if not e:
        raise HTTPException(404, "Étape introuvable")
    if e.statut != "en_cours":
        raise HTTPException(400, "Seule l'étape en cours peut être validée")
    if data.sauter:
        if not e.facultative:
            raise HTTPException(400, "Cette étape est obligatoire")
        if not roles & (set(COORDINATEURS) | {e.validateur}):
            raise HTTPException(403, "Non autorisé")
    elif e.validateur not in roles:
        raise HTTPException(403, f"Cette étape est validée par le participant « {e.validateur} »")
    else:
        deposes = {d.type for d in db.query(DocumentTransaction).filter(DocumentTransaction.transaction_id == tx.id).all()}
        manquants = [d for d in (e.documents_requis or []) if d not in deposes]
        if manquants:
            raise HTTPException(400, f"Document(s) requis manquant(s) : {', '.join(manquants)}")
    e.statut = "sautee" if data.sauter else "validee"
    e.validee_par, e.validee_le, e.commentaire = user.id, datetime.now(timezone.utc), data.commentaire
    suivante = db.query(EtapeTransaction).filter(EtapeTransaction.transaction_id == tx.id, EtapeTransaction.statut == "a_venir")\
        .order_by(EtapeTransaction.ordre).first()
    if suivante:
        suivante.statut = "en_cours"
        _message_systeme(db, tx, f"Étape « {e.libelle} » {'sautée' if data.sauter else 'validée'}. Étape suivante : « {suivante.libelle} ».")
    else:
        tx.statut, tx.cloturee_le = "finalisee", datetime.now(timezone.utc)
        b = db.query(Bien).filter(Bien.id == tx.bien_id).first()
        if b:
            b.statut = "vendu" if tx.type_operation == "vente" else "loue"
        _message_systeme(db, tx, "Toutes les étapes sont validées : transaction finalisée.")
    db.commit()
    journaliser(db, user, "transaction.etape_" + e.statut, "transaction", tx.id, {"etape": e.code, "commentaire": data.commentaire}, request)
    _notifier_participants(db, tx, "Avancement du dossier", f"{e.libelle} : {e.statut}", sauf=user.id)
    return dossier(tx.id, user, db)


class AnnulationIn(BaseModel):
    motif: str = Field(..., min_length=3, max_length=300)


@router.post("/{tx_id}/annuler")
def annuler(tx_id: int, data: AnnulationIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tx, roles = _ecriture(db, tx_id, user)
    if not roles & {"acheteur", "vendeur", "agence"}:
        raise HTTPException(403, "Seuls l'acheteur, le vendeur ou l'agence peuvent annuler")
    tx.statut, tx.motif_annulation, tx.cloturee_le = "annulee", data.motif, datetime.now(timezone.utc)
    b = db.query(Bien).filter(Bien.id == tx.bien_id).first()
    if b and b.statut == "en_transaction":
        b.statut = "disponible"
    _message_systeme(db, tx, f"Transaction annulée : {data.motif}")
    db.commit()
    journaliser(db, user, "transaction.annulee", "transaction", tx.id, {"motif": data.motif}, request)
    _notifier_participants(db, tx, "Transaction annulée", data.motif, sauf=user.id)
    return {"message": "Transaction annulée"}


# ── Documents ──
@router.post("/{tx_id}/documents")
def deposer(tx_id: int, request: Request, type: str = Form(...), nom: str = Form(...), etape_code: Optional[str] = Form(None),
            roles_autorises: Optional[str] = Form(None), fichier: UploadFile = File(...),
            user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """roles_autorises : liste séparée par des virgules (vide = tous les participants)."""
    tx, roles = _ecriture(db, tx_id, user)
    if type not in TYPES_DOCUMENT_TX:
        raise HTTPException(400, f"type : {', '.join(TYPES_DOCUMENT_TX)}")
    autorises = sorted({r.strip() for r in (roles_autorises or "").split(",") if r.strip()})
    if any(r not in ROLES_PARTICIPANT for r in autorises):
        raise HTTPException(400, "Rôle inconnu dans roles_autorises")
    if autorises:
        autorises = sorted(set(autorises) | roles)     # le déposant garde toujours l'accès
    chemin, taille = stockage.enregistrer_prive(fichier, f"transactions/{tx.id}", max_mo=25)
    d = DocumentTransaction(transaction_id=tx.id, etape_code=etape_code, type=type, nom=nom[:200], chemin=chemin,
                            taille=taille, roles_autorises=autorises or None, depose_par=user.id)
    db.add(d)
    # Fil visible de TOUS les participants : le nom d'un document réservé n'y figure pas
    _message_systeme(db, tx, f"Document réservé déposé (visible : {', '.join(autorises)})" if autorises
                     else f"Document déposé : {nom[:200]}")
    db.commit()
    journaliser(db, user, "transaction.document_depose", "transaction", tx.id, {"document_id": d.id, "type": type}, request)
    return {"id": d.id, "type": d.type, "nom": d.nom, "roles_autorises": d.roles_autorises or []}


@router.get("/{tx_id}/documents/{doc_id}/fichier")
def telecharger(tx_id: int, doc_id: int, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tx, roles = _acces(db, tx_id, user)
    d = next((x for x in _docs_visibles(db, tx.id, roles) if x.id == doc_id), None)
    if not d:
        raise HTTPException(404, "Document introuvable")
    journaliser(db, user, "transaction.document_consulte", "transaction", tx.id, {"document_id": d.id}, request)
    return FileResponse(stockage.chemin_absolu(d.chemin), filename=d.nom + "." + d.chemin.rsplit(".", 1)[-1],
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


# ── Tâches ──
class TacheIn(BaseModel):
    titre: str = Field(..., min_length=2, max_length=200)
    etape_code: Optional[str] = None
    role_assigne: Optional[str] = None
    user_assigne: Optional[int] = None
    echeance: Optional[date] = None


@router.post("/{tx_id}/taches")
def creer_tache(tx_id: int, data: TacheIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tx, roles = _ecriture(db, tx_id, user)
    if data.role_assigne and data.role_assigne not in ROLES_PARTICIPANT:
        raise HTTPException(400, "Rôle inconnu")
    if data.user_assigne and not db.query(Participant).filter(
            Participant.transaction_id == tx.id, Participant.user_id == data.user_assigne, Participant.actif.is_(True)).first():
        raise HTTPException(400, "La personne assignée doit participer au dossier")
    t = TacheTransaction(transaction_id=tx.id, cree_par=user.id, **data.model_dump())
    db.add(t)
    db.commit()
    if data.user_assigne:
        notifier(db, data.user_assigne, "transaction", "Nouvelle tâche", f"{tx.reference} — {data.titre}",
                 action="transaction", donnees={"transaction_id": tx.id})
    return {"id": t.id, "titre": t.titre, "statut": t.statut}


@router.post("/{tx_id}/taches/{tache_id}/faite")
def tache_faite(tx_id: int, tache_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tx, roles = _ecriture(db, tx_id, user)
    t = db.query(TacheTransaction).filter(TacheTransaction.id == tache_id, TacheTransaction.transaction_id == tx.id).first()
    if not t:
        raise HTTPException(404, "Tâche introuvable")
    if not (t.user_assigne == user.id or (t.role_assigne and t.role_assigne in roles) or roles & set(COORDINATEURS)):
        raise HTTPException(403, "Tâche assignée à un autre participant")
    t.statut, t.faite_par, t.faite_le = "faite", user.id, datetime.now(timezone.utc)
    db.commit()
    return {"id": t.id, "statut": t.statut}


# ── Fil de discussion et historique ──
class MessageIn(BaseModel):
    contenu: str = Field(..., min_length=1, max_length=5000)


@router.get("/{tx_id}/messages")
def messages(tx_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tx, _ = _acces(db, tx_id, user)
    msgs = db.query(MessageTransaction).filter(MessageTransaction.transaction_id == tx.id).order_by(MessageTransaction.id).all()
    auteurs = {u.id: u for u in db.query(User).filter(User.id.in_({m.auteur_id for m in msgs if m.auteur_id})).all()}
    return [{"id": m.id, "systeme": m.systeme, "auteur_id": m.auteur_id,
             "auteur": "REZI" if m.systeme else (f"{auteurs[m.auteur_id].prenom} {auteurs[m.auteur_id].nom}" if m.auteur_id in auteurs else ""),
             "contenu": m.contenu, "date": m.created_at} for m in msgs]


@router.post("/{tx_id}/messages")
def ecrire(tx_id: int, data: MessageIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    tx, roles = _acces(db, tx_id, user)
    if roles == {"plateforme"}:
        raise HTTPException(403, "Accès en lecture seule")
    m = MessageTransaction(transaction_id=tx.id, auteur_id=user.id, contenu=data.contenu)
    db.add(m)
    db.commit()
    _notifier_participants(db, tx, "Nouveau message sur le dossier", data.contenu[:80], sauf=user.id)
    return {"id": m.id}


@router.get("/{tx_id}/historique")
def historique(tx_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Traçabilité : toutes les actions enregistrées sur le dossier (qui, quoi, quand)."""
    tx, _ = _acces(db, tx_id, user)
    lignes = db.query(JournalAudit).filter(JournalAudit.objet_type == "transaction", JournalAudit.objet_id == tx.id)\
        .order_by(JournalAudit.id).all()
    noms = {u.id: f"{u.prenom} {u.nom}" for u in db.query(User).filter(User.id.in_({x.acteur_id for x in lignes if x.acteur_id})).all()}
    return [{"date": x.created_at, "action": x.action, "acteur": noms.get(x.acteur_id, "REZI"),
             "details": {k: v for k, v in (x.details or {}).items() if k != "commentaire"} | (
                 {"commentaire": x.details["commentaire"]} if x.details and x.details.get("commentaire") else {})}
            for x in lignes]

