"""
API des biens immobiliers : /api/biens

  - recherche publique (biens publiés), fiche, création / modification par le propriétaire
    ou par les membres habilités de l'organisation (agence) ;
  - médias (photos, vidéo, plans, visite 360°, modèle 3D), documents PRIVÉS du dossier, mandats ;
  - structure physique : parcelles (GeoJSON), bâtiments, niveaux, lots.
"""
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from geoalchemy2 import Geography
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import cast, func, or_, text
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from modules.biens.models import (Bien, MediaBien, DocumentBien, Mandat, Parcelle, Batiment, Niveau, Lot,
                                  TYPES_BIEN, CATEGORIES, MODES, STATUTS_COMMERCIAUX, TYPES_MEDIA,
                                  TYPES_DOCUMENT, TYPES_MANDAT)
from modules.organisations.acces import exiger, role_dans, organisations_de, GESTION
from routers.auth import get_current_active_user, utilisateur_depuis_jeton
from services import idempotence
from services.audit import journaliser
from services.devises import verifier_devise
from services import stockage
from modules.commun import Montant, _nombre as _nb

router = APIRouter()

PUBLIES = ("disponible", "sous_mandat", "sous_offre")


def utilisateur_optionnel(request: Request, db: Session = Depends(get_db)):
    """Utilisateur connecté s'il envoie un jeton valide, sinon None (pages publiques)."""
    entete = request.headers.get("authorization", "")
    if entete.lower().startswith("bearer "):
        return utilisateur_depuis_jeton(entete[7:], db)
    return None


# ══ Schémas ══
class BienIn(BaseModel):
    titre: str = Field(..., min_length=3, max_length=200)
    description: Optional[str] = Field(None, max_length=10000)
    type_bien: str
    categorie: str = "residentiel"
    mode: str = "vente"
    organisation_id: Optional[int] = None
    luxe: bool = False
    prix_vente: Optional[Montant] = Field(None, ge=0, le=Decimal("1e13"))
    loyer_mensuel: Optional[Montant] = Field(None, ge=0, le=Decimal("1e11"))
    prix_nuit: Optional[Montant] = Field(None, ge=0, le=Decimal("1e9"))
    devise: str = "XOF"
    surface_terrain_m2: Optional[Montant] = Field(None, ge=0)
    surface_batie_m2: Optional[Montant] = Field(None, ge=0)
    nb_pieces: Optional[int] = Field(None, ge=0, le=500)
    nb_chambres: Optional[int] = Field(None, ge=0, le=500)
    nb_salles_eau: Optional[int] = Field(None, ge=0, le=500)
    equipements: Optional[List[str]] = None
    adresse: Optional[str] = Field(None, max_length=300)
    ville: Optional[str] = Field(None, max_length=100)
    commune: Optional[str] = Field(None, max_length=100)
    quartier: Optional[str] = Field(None, max_length=100)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    parcelle_id: Optional[int] = None
    batiment_id: Optional[int] = None
    lot_id: Optional[int] = None
    video_url: Optional[str] = Field(None, max_length=500)
    visite_360_url: Optional[str] = Field(None, max_length=500)
    modele_3d_url: Optional[str] = Field(None, max_length=500)

    @field_validator("type_bien")
    @classmethod
    def _type(cls, v):
        if v not in TYPES_BIEN:
            raise ValueError(f"type_bien : {', '.join(TYPES_BIEN)}")
        return v

    @field_validator("categorie")
    @classmethod
    def _cat(cls, v):
        if v not in CATEGORIES:
            raise ValueError(f"categorie : {', '.join(CATEGORIES)}")
        return v

    @field_validator("mode")
    @classmethod
    def _mode(cls, v):
        if v not in MODES:
            raise ValueError(f"mode : {', '.join(MODES)}")
        return v

    @field_validator("video_url", "visite_360_url", "modele_3d_url")
    @classmethod
    def _url(cls, v):
        if v and not (v.startswith("https://") or v.startswith("/uploads/")):
            raise ValueError("adresse https:// attendue")
        return v


class LienVisite(BaseModel):
    vers: int
    yaw: float = Field(..., ge=-180, le=180)
    pitch: float = Field(..., ge=-90, le=90)
    texte: Optional[str] = Field(None, max_length=100)


class MediaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str
    url: str
    titre: Optional[str] = None
    piece: Optional[str] = None
    liens: Optional[List[LienVisite]] = None
    ordre: int


class MediaMaj(BaseModel):
    """Champs modifiables d'un média ; ceux qui sont omis ne changent pas."""
    titre: Optional[str] = Field(None, max_length=200)
    piece: Optional[str] = Field(None, max_length=100)
    ordre: Optional[int] = Field(None, ge=0, le=10000)
    liens: Optional[List[LienVisite]] = Field(None, max_length=20)


class BienOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reference: str
    titre: str
    description: Optional[str] = None
    type_bien: str
    categorie: str
    mode: str
    statut: str
    luxe: bool
    organisation_id: Optional[int] = None
    proprietaire_user_id: Optional[int] = None
    residence_id: Optional[int] = None
    parcelle_id: Optional[int] = None
    batiment_id: Optional[int] = None
    lot_id: Optional[int] = None
    prix_vente: Optional[Montant] = None
    loyer_mensuel: Optional[Montant] = None
    prix_nuit: Optional[Montant] = None
    devise: str
    surface_terrain_m2: Optional[Montant] = None
    surface_batie_m2: Optional[Montant] = None
    nb_pieces: Optional[int] = None
    nb_chambres: Optional[int] = None
    nb_salles_eau: Optional[int] = None
    equipements: Optional[List[str]] = None
    adresse: Optional[str] = None
    ville: Optional[str] = None
    commune: Optional[str] = None
    quartier: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    video_url: Optional[str] = None
    visite_360_url: Optional[str] = None
    modele_3d_url: Optional[str] = None
    medias: List[MediaOut] = []
    distance_km: Optional[float] = None
    peut_modifier: bool = False
    created_at: Optional[datetime] = None


# ══ Droits ══
def peut_modifier(db: Session, user, bien: Bien) -> bool:
    if user is None:
        return False
    if user.role == "admin" or bien.proprietaire_user_id == user.id or bien.cree_par == user.id:
        return True
    return bool(bien.organisation_id) and role_dans(db, user, bien.organisation_id) in GESTION


def _visible(db: Session, user, bien: Bien) -> bool:
    if bien.statut in PUBLIES and bien.archived_at is None:
        return True
    if peut_modifier(db, user, bien):
        return True
    return bool(user and bien.organisation_id and role_dans(db, user, bien.organisation_id))


def _bien(db: Session, bien_id: int) -> Bien:
    b = db.query(Bien).filter(Bien.id == bien_id).first()
    if not b:
        raise HTTPException(404, "Bien introuvable")
    return b


def _modifiable(db: Session, user, bien_id: int) -> Bien:
    b = _bien(db, bien_id)
    if not peut_modifier(db, user, b):
        raise HTTPException(403, "Vous ne pouvez pas modifier ce bien")
    return b


def _out(db, user, b: Bien, distance=None) -> BienOut:
    o = BienOut.model_validate(b)
    o.peut_modifier = peut_modifier(db, user, b)
    o.distance_km = distance
    return o


def nouvelle_reference(db: Session) -> str:
    n = db.execute(text("SELECT nextval('biens_reference_seq')")).scalar()
    return f"RZ-{date.today():%Y}-{n:06d}"


def _verifier_rattachements(db: Session, user, data: BienIn):
    if data.organisation_id:
        exiger(db, user, data.organisation_id, roles=GESTION)
    for modele, cle in ((Parcelle, "parcelle_id"), (Batiment, "batiment_id"), (Lot, "lot_id")):
        val = getattr(data, cle)
        if val and not db.query(modele).filter(modele.id == val).first():
            raise HTTPException(400, f"{cle} inconnu")
    data.devise = verifier_devise(data.devise)


# ══ Biens ══
@router.post("/", response_model=BienOut)
def creer_bien(data: BienIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    # même formulaire envoyé deux fois (double clic, réseau lent) : le bien déjà créé est renvoyé
    existant = idempotence.deja_cree(db, request, user.id, "bien")
    if existant and (b := db.query(Bien).filter(Bien.id == existant).first()):
        return _out(db, user, b)
    _verifier_rattachements(db, user, data)
    b = Bien(**data.model_dump(), reference=nouvelle_reference(db), cree_par=user.id,
             proprietaire_user_id=None if data.organisation_id else user.id, statut="brouillon")
    db.add(b)
    db.flush()
    if not idempotence.memoriser(db, request, user.id, "bien", b.id):    # envoi simultané : l'autre a gagné
        db.rollback()
        return _out(db, user, db.query(Bien).filter(Bien.id == idempotence.deja_cree(db, request, user.id, "bien")).first())
    db.commit()
    db.refresh(b)
    journaliser(db, user, "bien.cree", "bien", b.id, {"reference": b.reference}, request)
    return _out(db, user, b)


@router.get("/", response_model=List[BienOut])
def rechercher(
    mode: Optional[str] = None, type_bien: Optional[str] = None, ville: Optional[str] = None,
    quartier: Optional[str] = None, prix_min: Optional[Decimal] = None, prix_max: Optional[Decimal] = None,
    chambres_min: Optional[int] = None, surface_min: Optional[Decimal] = None, luxe: Optional[bool] = None,
    lat: Optional[float] = None, lng: Optional[float] = None, rayon_km: Optional[float] = None,
    organisation_id: Optional[int] = None, mes_biens: bool = False, q: Optional[str] = None,
    limit: int = Query(50, le=200), offset: int = 0,
    user=Depends(utilisateur_optionnel), db: Session = Depends(get_db),
):
    """Biens publiés (ou, avec `mes_biens=true`, les miens et ceux de mes organisations, brouillons compris)."""
    qy = db.query(Bien).filter(Bien.archived_at.is_(None))
    if mes_biens:
        if not user:
            raise HTTPException(401, "Connexion requise")
        orgs = organisations_de(db, user)
        qy = qy.filter(or_(Bien.proprietaire_user_id == user.id, Bien.cree_par == user.id,
                           Bien.organisation_id.in_(orgs) if orgs else False))
    else:
        qy = qy.filter(Bien.statut.in_(PUBLIES))
    if mode:
        qy = qy.filter(Bien.mode.in_([mode, "vente_location"]) if mode in ("vente", "location") else Bien.mode == mode)
    if type_bien:
        qy = qy.filter(Bien.type_bien == type_bien)
    if ville:
        qy = qy.filter(Bien.ville.ilike(f"%{ville}%"))
    if quartier:
        qy = qy.filter(Bien.quartier.ilike(f"%{quartier}%"))
    if q:
        qy = qy.filter(or_(Bien.titre.ilike(f"%{q}%"), Bien.description.ilike(f"%{q}%"), Bien.reference == q.upper()))
    prix = {"location": Bien.loyer_mensuel, "location_saisonniere": Bien.prix_nuit}.get(mode, Bien.prix_vente)
    if prix_min is not None:
        qy = qy.filter(prix >= prix_min)
    if prix_max is not None:
        qy = qy.filter(prix <= prix_max)
    if chambres_min:
        qy = qy.filter(Bien.nb_chambres >= chambres_min)
    if surface_min:
        qy = qy.filter(or_(Bien.surface_batie_m2 >= surface_min, Bien.surface_terrain_m2 >= surface_min))
    if luxe is not None:
        qy = qy.filter(Bien.luxe.is_(luxe))
    if organisation_id:
        qy = qy.filter(Bien.organisation_id == organisation_id)
    distances = {}
    if lat is not None and lng is not None:
        point = cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)
        dist = func.ST_Distance(Bien.geom, point)
        if rayon_km:
            qy = qy.filter(func.ST_DWithin(Bien.geom, point, min(rayon_km, 500) * 1000))
        lignes = qy.add_columns(dist).order_by(dist.nullslast(), Bien.id).offset(offset).limit(limit).all()
        biens = [b for b, _ in lignes]
        distances = {b.id: (round(d / 1000, 2) if d is not None else None) for b, d in lignes}
    else:
        biens = qy.order_by(Bien.id.desc()).offset(offset).limit(limit).all()
    return [_out(db, user, b, distances.get(b.id)) for b in biens]


@router.get("/{bien_id}", response_model=BienOut)
def fiche(bien_id: int, user=Depends(utilisateur_optionnel), db: Session = Depends(get_db)):
    b = _bien(db, bien_id)
    if not _visible(db, user, b):
        raise HTTPException(404, "Bien introuvable")
    return _out(db, user, b)


@router.put("/{bien_id}", response_model=BienOut)
def modifier_bien(bien_id: int, data: BienIn, request: Request, user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    b = _modifiable(db, user, bien_id)
    _verifier_rattachements(db, user, data)
    for k, v in data.model_dump().items():
        setattr(b, k, v)
    db.commit()
    db.refresh(b)
    journaliser(db, user, "bien.modifie", "bien", b.id, None, request)
    return _out(db, user, b)


class StatutIn(BaseModel):
    statut: str


@router.post("/{bien_id}/statut", response_model=BienOut)
def changer_statut(bien_id: int, data: StatutIn, request: Request, user: User = Depends(get_current_active_user),
                   db: Session = Depends(get_db)):
    b = _modifiable(db, user, bien_id)
    if data.statut not in STATUTS_COMMERCIAUX:
        raise HTTPException(400, f"Statut : {', '.join(STATUTS_COMMERCIAUX)}")
    if data.statut in PUBLIES and not (b.prix_vente or b.loyer_mensuel or b.prix_nuit):
        raise HTTPException(400, "Indiquez un prix avant de publier le bien")
    ancien, b.statut = b.statut, data.statut
    db.commit()
    db.refresh(b)
    journaliser(db, user, "bien.statut", "bien", b.id, {"avant": ancien, "apres": data.statut}, request)
    return _out(db, user, b)


@router.delete("/{bien_id}")
def archiver_bien(bien_id: int, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Retire le bien (archivé, jamais effacé : dossiers, offres et documents restent consultables)."""
    b = _modifiable(db, user, bien_id)
    b.archived_at = datetime.now(timezone.utc)
    db.commit()
    journaliser(db, user, "bien.archive", "bien", b.id, None, request)
    return {"message": "Bien archivé"}


# ══ Médias ══
@router.post("/{bien_id}/medias", response_model=MediaOut)
def ajouter_media(bien_id: int, request: Request, type: str = Form("photo"), titre: Optional[str] = Form(None),
                  piece: Optional[str] = Form(None), url: Optional[str] = Form(None),
                  fichier: Optional[UploadFile] = File(None),
                  user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Photo / plan : fichier image. Vidéo, visite 360°, modèle 3D : fichier (.jpg 360°, .glb) ou adresse https."""
    b = _modifiable(db, user, bien_id)
    if type not in TYPES_MEDIA:
        raise HTTPException(400, f"type : {', '.join(TYPES_MEDIA)}")
    if fichier is not None and fichier.filename:
        extensions = ("glb",) if type == "modele_3d" else stockage.IMAGES + (("pdf",) if type == "plan" else ())
        url = stockage.enregistrer_public(fichier, extensions, max_mo=50 if type in ("modele_3d", "visite_360") else None)
    elif not url or not url.startswith("https://"):
        raise HTTPException(400, "Fichier ou adresse https:// requis")
    ordre = (db.query(func.max(MediaBien.ordre)).filter(MediaBien.bien_id == b.id).scalar() or 0) + 1
    m = MediaBien(bien_id=b.id, type=type, url=url, titre=titre, piece=piece, ordre=ordre)
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


@router.patch("/{bien_id}/medias/{media_id}", response_model=MediaOut)
def modifier_media(bien_id: int, media_id: int, data: MediaMaj, user: User = Depends(get_current_active_user),
                   db: Session = Depends(get_db)):
    """Nom de pièce, titre, ordre ; pour une visite 360°, passages vers les autres pièces."""
    _modifiable(db, user, bien_id)
    m = db.query(MediaBien).filter(MediaBien.id == media_id, MediaBien.bien_id == bien_id).first()
    if not m:
        raise HTTPException(404, "Média introuvable")
    champs = data.model_dump(exclude_unset=True)
    if "liens" in champs:
        if m.type != "visite_360":
            raise HTTPException(400, "Les passages ne concernent que les visites 360°")
        cibles = {x.id for x in db.query(MediaBien).filter(MediaBien.bien_id == bien_id, MediaBien.type == "visite_360").all()}
        for lien in data.liens or []:
            if lien.vers not in cibles or lien.vers == m.id:
                raise HTTPException(400, "Un passage mène à une autre visite 360° de ce bien")
        champs["liens"] = [x.model_dump() for x in data.liens or []]
    for k, v in champs.items():
        setattr(m, k, (v.strip() or None) if isinstance(v, str) else v)
    db.commit()
    db.refresh(m)
    return m


@router.delete("/{bien_id}/medias/{media_id}")
def retirer_media(bien_id: int, media_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    _modifiable(db, user, bien_id)
    n = db.query(MediaBien).filter(MediaBien.id == media_id, MediaBien.bien_id == bien_id).delete()
    if not n:
        raise HTTPException(404, "Média introuvable")
    # les passages des autres pièces qui menaient à ce média disparaissent avec lui
    for autre in db.query(MediaBien).filter(MediaBien.bien_id == bien_id, MediaBien.liens.isnot(None)).all():
        restants = [x for x in (autre.liens or []) if x.get("vers") != media_id]
        if restants != (autre.liens or []):
            autre.liens = restants
    db.commit()
    return {"message": "Média retiré"}


# ══ Documents (privés) ══
class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str
    nom: str
    taille: Optional[int] = None
    public: bool
    created_at: Optional[datetime] = None


@router.post("/{bien_id}/documents", response_model=DocumentOut)
def deposer_document(bien_id: int, request: Request, type: str = Form(...), nom: str = Form(...),
                     public: bool = Form(False), fichier: UploadFile = File(...),
                     user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    b = _modifiable(db, user, bien_id)
    if type not in TYPES_DOCUMENT:
        raise HTTPException(400, f"type : {', '.join(TYPES_DOCUMENT)}")
    chemin, taille = stockage.enregistrer_prive(fichier, f"biens/{b.id}", max_mo=25)
    d = DocumentBien(bien_id=b.id, type=type, nom=nom[:200], chemin=chemin, taille=taille, public=public, depose_par=user.id)
    db.add(d)
    db.commit()
    db.refresh(d)
    journaliser(db, user, "bien.document_depose", "bien", b.id, {"document_id": d.id, "type": type}, request)
    return d


@router.get("/{bien_id}/documents", response_model=List[DocumentOut])
def lister_documents(bien_id: int, user=Depends(utilisateur_optionnel), db: Session = Depends(get_db)):
    b = _bien(db, bien_id)
    if not _visible(db, user, b):
        raise HTTPException(404, "Bien introuvable")
    q = db.query(DocumentBien).filter(DocumentBien.bien_id == b.id)
    if not peut_modifier(db, user, b):
        q = q.filter(DocumentBien.public.is_(True))
    return q.order_by(DocumentBien.id).all()


@router.get("/{bien_id}/documents/{doc_id}/fichier")
def telecharger_document(bien_id: int, doc_id: int, request: Request, user=Depends(utilisateur_optionnel),
                         db: Session = Depends(get_db)):
    b = _bien(db, bien_id)
    d = db.query(DocumentBien).filter(DocumentBien.id == doc_id, DocumentBien.bien_id == bien_id).first()
    if not d or not _visible(db, user, b) or not (d.public or peut_modifier(db, user, b)):
        raise HTTPException(404, "Document introuvable")
    if not d.public:
        journaliser(db, user, "bien.document_consulte", "bien", b.id, {"document_id": d.id}, request)
    return FileResponse(stockage.chemin_absolu(d.chemin), filename=d.nom + "." + d.chemin.rsplit(".", 1)[-1],
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


# ══ Mandats ══
class MandatIn(BaseModel):
    organisation_id: int
    type: str
    numero: Optional[str] = Field(None, max_length=50)
    date_debut: date
    date_fin: Optional[date] = None
    commission_pct: Optional[Montant] = Field(None, ge=0, le=100)


class MandatOut(MandatIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    bien_id: int
    statut: str


@router.post("/{bien_id}/mandats", response_model=MandatOut)
def creer_mandat(bien_id: int, data: MandatIn, request: Request, user: User = Depends(get_current_active_user),
                 db: Session = Depends(get_db)):
    b = _modifiable(db, user, bien_id)
    exiger(db, user, data.organisation_id, roles=GESTION)
    if data.type not in TYPES_MANDAT:
        raise HTTPException(400, f"type : {', '.join(TYPES_MANDAT)}")
    if data.date_fin and data.date_fin < data.date_debut:
        raise HTTPException(400, "La fin du mandat précède son début")
    if data.type == "exclusif" and db.query(Mandat).filter(Mandat.bien_id == b.id, Mandat.statut == "actif",
                                                          Mandat.type == "exclusif").first():
        raise HTTPException(400, "Un mandat exclusif est déjà actif sur ce bien")
    m = Mandat(bien_id=b.id, **data.model_dump())
    db.add(m)
    if b.statut in ("brouillon", "disponible"):
        b.statut = "sous_mandat" if (b.prix_vente or b.loyer_mensuel or b.prix_nuit) else b.statut
    b.organisation_id = b.organisation_id or data.organisation_id
    db.commit()
    db.refresh(m)
    journaliser(db, user, "bien.mandat_cree", "bien", b.id, {"mandat_id": m.id, "type": m.type}, request)
    return m


@router.get("/{bien_id}/mandats", response_model=List[MandatOut])
def mandats(bien_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    b = _bien(db, bien_id)
    if not peut_modifier(db, user, b):
        raise HTTPException(403, "Réservé au propriétaire et à l'agence")
    return db.query(Mandat).filter(Mandat.bien_id == b.id).order_by(Mandat.id).all()


# ══ Structure physique : parcelles, bâtiments, niveaux, lots ══
class ParcelleIn(BaseModel):
    organisation_id: Optional[int] = None
    reference_cadastrale: Optional[str] = Field(None, max_length=100)
    numero_titre_foncier: Optional[str] = Field(None, max_length=100)
    commune: Optional[str] = None
    ville: Optional[str] = None
    surface_m2: Optional[Montant] = Field(None, ge=0)
    geometrie: Optional[dict] = None       # GeoJSON Polygon / MultiPolygon (WGS84)
    source_geometrie: Optional[str] = Field(None, max_length=200)


def _geometrie_sql(geojson: dict, multi=True):
    if not geojson:
        return None
    if geojson.get("type") not in ("Polygon", "MultiPolygon"):
        raise HTTPException(400, "Géométrie GeoJSON de type Polygon ou MultiPolygon attendue")
    g = func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(geojson)), 4326)
    if multi:
        g = func.ST_Multi(g)
    return cast(g, Geography)


def parcelle_dict(db: Session, p: Parcelle) -> dict:
    # Calculs faits sur la colonne geography en base (surface géodésique en m²)
    geo, surface_calculee = db.query(func.ST_AsGeoJSON(Parcelle.geom), func.ST_Area(Parcelle.geom))\
        .filter(Parcelle.id == p.id).one()
    return {"id": p.id, "organisation_id": p.organisation_id, "reference_cadastrale": p.reference_cadastrale,
            "numero_titre_foncier": p.numero_titre_foncier, "commune": p.commune, "ville": p.ville,
            "surface_m2": _nb(p.surface_m2), "surface_calculee_m2": round(surface_calculee, 1) if surface_calculee else None,
            "source_geometrie": p.source_geometrie, "geometrie": json.loads(geo) if geo else None}


@router.post("/structure/parcelles")
def creer_parcelle(data: ParcelleIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    if data.organisation_id:
        exiger(db, user, data.organisation_id, roles=GESTION)
    p = Parcelle(**data.model_dump(exclude={"geometrie"}), cree_par=user.id)
    db.add(p)
    db.flush()
    if data.geometrie:
        try:
            with db.begin_nested():
                db.query(Parcelle).filter(Parcelle.id == p.id).update({"geom": _geometrie_sql(data.geometrie)},
                                                                     synchronize_session=False)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(400, "Géométrie GeoJSON invalide")
    db.commit()
    db.refresh(p)
    journaliser(db, user, "parcelle.creee", "parcelle", p.id, None, request)
    return parcelle_dict(db, p)


@router.get("/structure/parcelles/{parcelle_id}")
def lire_parcelle(parcelle_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    p = db.query(Parcelle).filter(Parcelle.id == parcelle_id).first()
    if not p:
        raise HTTPException(404, "Parcelle introuvable")
    if p.organisation_id:
        if not role_dans(db, user, p.organisation_id):
            raise HTTPException(404, "Parcelle introuvable")
    elif user.role != "admin" and p.cree_par != user.id:
        raise HTTPException(404, "Parcelle introuvable")
    return parcelle_dict(db, p)


class BatimentIn(BaseModel):
    organisation_id: Optional[int] = None
    parcelle_id: Optional[int] = None
    nom: str = Field(..., min_length=1, max_length=200)
    adresse: Optional[str] = None
    ville: Optional[str] = None
    annee_construction: Optional[int] = Field(None, ge=1800, le=2100)
    nb_niveaux: Optional[int] = Field(None, ge=0, le=200)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    modele_3d_url: Optional[str] = None


class NiveauIn(BaseModel):
    numero: int = Field(..., ge=-10, le=200)
    nom: Optional[str] = None
    plan_url: Optional[str] = None


class LotIn(BaseModel):
    reference: str = Field(..., min_length=1, max_length=50)
    niveau_id: Optional[int] = None
    type: Optional[str] = None
    surface_m2: Optional[Montant] = Field(None, ge=0)
    nb_pieces: Optional[int] = Field(None, ge=0)


def _batiment_modifiable(db: Session, user, batiment_id: int) -> Batiment:
    bat = db.query(Batiment).filter(Batiment.id == batiment_id).first()
    if not bat:
        raise HTTPException(404, "Bâtiment introuvable")
    if bat.organisation_id:
        exiger(db, user, bat.organisation_id, roles=GESTION)
    elif user.role != "admin" and bat.cree_par != user.id:
        raise HTTPException(403, "Vous ne pouvez pas modifier ce bâtiment")
    return bat


def batiment_dict(db: Session, bat: Batiment) -> dict:
    lots = db.query(Lot).filter(Lot.batiment_id == bat.id).order_by(Lot.reference).all()
    return {"id": bat.id, "nom": bat.nom, "organisation_id": bat.organisation_id, "parcelle_id": bat.parcelle_id,
            "adresse": bat.adresse, "ville": bat.ville, "annee_construction": bat.annee_construction,
            "nb_niveaux": bat.nb_niveaux, "latitude": bat.latitude, "longitude": bat.longitude,
            "modele_3d_url": bat.modele_3d_url,
            "niveaux": [{"id": n.id, "numero": n.numero, "nom": n.nom, "plan_url": n.plan_url} for n in bat.niveaux],
            "lots": [{"id": lt.id, "reference": lt.reference, "niveau_id": lt.niveau_id, "type": lt.type,
                      "surface_m2": _nb(lt.surface_m2), "nb_pieces": lt.nb_pieces} for lt in lots]}


@router.post("/structure/batiments")
def creer_batiment(data: BatimentIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    if data.organisation_id:
        exiger(db, user, data.organisation_id, roles=GESTION)
    if data.parcelle_id and not db.query(Parcelle).filter(Parcelle.id == data.parcelle_id).first():
        raise HTTPException(400, "parcelle_id inconnu")
    bat = Batiment(**data.model_dump(), cree_par=user.id)
    db.add(bat)
    db.commit()
    db.refresh(bat)
    journaliser(db, user, "batiment.cree", "batiment", bat.id, {"nom": bat.nom}, request)
    return batiment_dict(db, bat)


@router.get("/structure/batiments")
def lister_batiments(organisation_id: Optional[int] = None, user: User = Depends(get_current_active_user),
                     db: Session = Depends(get_db)):
    """Bâtiments d'une organisation (membres, y compris lecteurs) ou, sans organisation, ceux que j'ai créés."""
    q = db.query(Batiment)
    if organisation_id:
        if not role_dans(db, user, organisation_id) and user.role != "admin":
            raise HTTPException(403, "Réservé aux membres de l'organisation")
        q = q.filter(Batiment.organisation_id == organisation_id)
    else:
        q = q.filter(Batiment.cree_par == user.id)
    return [batiment_dict(db, b) for b in q.order_by(Batiment.nom).limit(500).all()]


@router.get("/structure/batiments/{batiment_id}")
def lire_batiment(batiment_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    return batiment_dict(db, _batiment_modifiable(db, user, batiment_id))


@router.post("/structure/batiments/{batiment_id}/niveaux")
def ajouter_niveau(batiment_id: int, data: NiveauIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    bat = _batiment_modifiable(db, user, batiment_id)
    if db.query(Niveau).filter(Niveau.batiment_id == bat.id, Niveau.numero == data.numero).first():
        raise HTTPException(400, "Ce niveau existe déjà")
    db.add(Niveau(batiment_id=bat.id, **data.model_dump()))
    db.commit()
    db.refresh(bat)
    return batiment_dict(db, bat)


@router.post("/structure/batiments/{batiment_id}/niveaux/{niveau_id}/plan")
def plan_niveau(batiment_id: int, niveau_id: int, request: Request, fichier: UploadFile = File(...),
                user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Plan d'un niveau (image ou PDF fourni par l'architecte / le géomètre) ; remplace le précédent."""
    bat = _batiment_modifiable(db, user, batiment_id)
    n = db.query(Niveau).filter(Niveau.id == niveau_id, Niveau.batiment_id == bat.id).first()
    if not n:
        raise HTTPException(404, "Niveau introuvable")
    n.plan_url = stockage.enregistrer_public(fichier, stockage.IMAGES + ("pdf",))
    db.commit()
    journaliser(db, user, "batiment.plan_niveau", "batiment", bat.id, {"niveau": n.numero}, request)
    db.refresh(bat)
    return batiment_dict(db, bat)


@router.post("/structure/batiments/{batiment_id}/lots")
def ajouter_lot(batiment_id: int, data: LotIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    bat = _batiment_modifiable(db, user, batiment_id)
    if data.niveau_id and not db.query(Niveau).filter(Niveau.id == data.niveau_id, Niveau.batiment_id == bat.id).first():
        raise HTTPException(400, "Ce niveau n'appartient pas au bâtiment")
    if db.query(Lot).filter(Lot.batiment_id == bat.id, Lot.reference == data.reference).first():
        raise HTTPException(400, "Référence de lot déjà utilisée dans ce bâtiment")
    db.add(Lot(batiment_id=bat.id, **data.model_dump()))
    db.commit()
    return batiment_dict(db, bat)
