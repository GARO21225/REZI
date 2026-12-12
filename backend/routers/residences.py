from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, Request
from geoalchemy2 import Geography
from sqlalchemy import String, cast, func
from sqlalchemy.orm import Session
from typing import Optional, List
import json
from datetime import datetime, timezone

from database import get_db
from models.residence import Residence
from models.user import User
from routers.auth import get_current_active_user, save_file
from services.limitation import limiter, noter
from services.devises import verifier_devise
from services.audit import journaliser
from decimal import Decimal
from pydantic import BaseModel, Field
from datetime import date
from fastapi.responses import Response
from services import sejours
from services.sejours import POLITIQUES

router = APIRouter()

def distance_km(lat1, lon1, lat2, lon2):
    from math import radians, sin, cos, sqrt, atan2
    if None in (lat1, lon1, lat2, lon2):
        return None
    la1, lo1, la2, lo2 = map(radians, [lat1, lon1, lat2, lon2])
    a = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return round(6371 * 2 * atan2(sqrt(a), sqrt(1 - a)), 1)


def res_to_dict(r, user_lat=None, user_lng=None):
    dist = distance_km(user_lat, user_lng, r.latitude, r.longitude) if user_lat is not None and user_lng is not None else None
    photos = [p for p in [r.photo_facade_url, *(r.photos_supplementaires or [])] if p]
    return {
        "id": r.id, "titre": r.titre, "description": r.description,
        "adresse": r.adresse, "ville": r.ville, "commune": r.commune, "quartier": r.quartier,
        "latitude": r.latitude, "longitude": r.longitude,
        "type_logement": r.type_logement, "prix_par_nuit": r.prix_par_nuit, "devise": r.devise or "XOF",
        "capacite": r.capacite, "nb_chambres": r.nb_chambres,
        "nb_salles_bain": r.nb_salles_bain, "superficie": r.superficie,
        "equipements": r.equipements or [],
        "disponible": r.disponible,
        "photo_facade_url": r.photo_facade_url,
        "photos_supplementaires": r.photos_supplementaires or [],
        "proprietaire_id": r.proprietaire_id,
        "note_moyenne": r.note_moyenne or 0.0,
        "nb_avis": r.nb_avis or 0,
        "distance_km": dist,
        "archive": r.archived_at is not None,
        "frais_menage": float(r.frais_menage or 0), "sejour_min_nuits": r.sejour_min_nuits or 1,
        "reduction_semaine_pct": r.reduction_semaine_pct or 0, "reduction_mois_pct": r.reduction_mois_pct or 0,
        "reservation_instantanee": bool(r.reservation_instantanee),
        "politique_annulation": r.politique_annulation or "moderee",
        "conditions_annulation": POLITIQUES.get(r.politique_annulation or "moderee", ""),
        "heure_arrivee": r.heure_arrivee or "14:00", "heure_depart": r.heure_depart or "11:00",
        "regles": r.regles,
        "created_at": str(r.created_at) if r.created_at else None,
        # Noms lus par l'application Flutter (mêmes valeurs)
        "type": r.type_logement, "prix": r.prix_par_nuit, "photos": photos, "note": r.note_moyenne or 0.0,
    }

@router.get("/")
def list_residences(
    ville: Optional[str] = None,
    type_logement: Optional[str] = None,
    type_alias: Optional[str] = Query(None, alias="type"),  # nom envoyé par l'application Flutter
    disponible: Optional[bool] = None,
    prix_min: Optional[float] = None,
    prix_max: Optional[float] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    rayon_km: Optional[float] = None,
    search: Optional[str] = None,
    date_debut: Optional[date] = None,
    date_fin: Optional[date] = None,
    voyageurs: Optional[int] = Query(None, ge=1, le=100),
    equipements: Optional[str] = None,
    tri: Optional[str] = Query(None, pattern="^(prix_asc|prix_desc|note|recent)$"),
    limit: int = Query(100, le=500),
    offset: int = 0,
    db: Session = Depends(get_db)
):
    q = db.query(Residence).filter(Residence.archived_at.is_(None))
    if ville: q = q.filter(Residence.ville.ilike(f"%{ville}%"))
    type_logement = type_logement or type_alias
    if type_logement: q = q.filter(Residence.type_logement == type_logement)
    if disponible is not None: q = q.filter(Residence.disponible == disponible)
    if prix_min: q = q.filter(Residence.prix_par_nuit >= prix_min)
    if prix_max: q = q.filter(Residence.prix_par_nuit <= prix_max)
    if search:
        s = f"%{search}%"
        q = q.filter(
            Residence.titre.ilike(s) |
            Residence.adresse.ilike(s) |
            Residence.ville.ilike(s) |
            Residence.description.ilike(s)
        )
    if date_debut and date_fin:
        # Comme sur les plateformes de réservation : seuls les logements libres sur toute la période
        if date_fin <= date_debut:
            raise HTTPException(400, "La date de départ doit suivre la date d'arrivée")
        occupes = sejours.ids_occupes(db, date_debut, date_fin)
        if occupes:
            q = q.filter(Residence.id.notin_(occupes))
        q = q.filter(Residence.disponible.is_(True), Residence.sejour_min_nuits <= (date_fin - date_debut).days)
    if voyageurs:
        q = q.filter((Residence.capacite.is_(None)) | (Residence.capacite >= voyageurs))
    if equipements:
        for e in [x.strip() for x in equipements.split(",") if x.strip()][:10]:
            q = q.filter(cast(Residence.equipements, String).ilike(f'%"{e}"%'))
    if tri and not (lat is not None and lng is not None and rayon_km):
        ordre = {"prix_asc": Residence.prix_par_nuit.asc(), "prix_desc": Residence.prix_par_nuit.desc(),
                 "note": Residence.note_moyenne.desc(), "recent": Residence.id.desc()}[tri]
        return [res_to_dict(r, lat, lng) for r in q.order_by(ordre, Residence.id.desc()).offset(offset).limit(limit).all()]
    if lat is not None and lng is not None and rayon_km:
        # Recherche par rayon avec PostGIS (index spatial GiST, distances géodésiques en mètres)
        point = _point(lat, lng)
        q = q.filter(func.ST_DWithin(Residence.geom, point, min(rayon_km, 500) * 1000))\
             .order_by(func.ST_Distance(Residence.geom, point), Residence.id)
        residences = q.offset(offset).limit(limit).all()
    else:
        residences = q.order_by(Residence.id.desc()).offset(offset).limit(limit).all()
    return [res_to_dict(r, lat, lng) for r in residences]

def _point(lat: float, lng: float):
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise HTTPException(400, "Coordonnées GPS invalides")
    return cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)


@router.get("/geojson")
def residences_geojson(
    bbox: Optional[str] = Query(None, description="minLng,minLat,maxLng,maxLat"),
    limit: int = Query(1000, le=5000),
    db: Session = Depends(get_db),
):
    """Résidences publiées au format GeoJSON (cartes, SIG, export)."""
    q = db.query(Residence).filter(Residence.archived_at.is_(None), Residence.geom.isnot(None))
    if bbox:
        try:
            x1, y1, x2, y2 = [float(v) for v in bbox.split(",")]
        except ValueError:
            raise HTTPException(400, "bbox attendu : minLng,minLat,maxLng,maxLat")
        enveloppe = cast(func.ST_MakeEnvelope(x1, y1, x2, y2, 4326), Geography)
        q = q.filter(func.ST_Intersects(Residence.geom, enveloppe))
    entites = []
    for r in q.order_by(Residence.id).limit(limit).all():
        entites.append({
            "type": "Feature",
            "id": r.id,
            "geometry": {"type": "Point", "coordinates": [r.longitude, r.latitude]},
            "properties": {
                "id": r.id, "titre": r.titre, "type_logement": r.type_logement, "ville": r.ville,
                "prix_par_nuit": r.prix_par_nuit, "disponible": r.disponible,
                "note_moyenne": r.note_moyenne or 0, "photo_facade_url": r.photo_facade_url,
            },
        })
    return {"type": "FeatureCollection", "features": entites}


@router.get("/{residence_id}")
def get_residence(residence_id: int, lat: Optional[float] = None, lng: Optional[float] = None, db: Session = Depends(get_db)):
    r = db.query(Residence).filter(Residence.id == residence_id).first()
    if not r: raise HTTPException(404, "Résidence introuvable")
    return {**res_to_dict(r, lat, lng), **immersion(db, r)}


def immersion(db: Session, r) -> dict:
    """Visites 360° et maquette 3D de la résidence : portées par son bien (module biens), où le
    propriétaire les dépose (POST /api/biens/{bien_id}/medias, type visite_360 ou modele_3d)."""
    from modules.biens.models import Bien, MediaBien
    b = db.query(Bien).filter(Bien.residence_id == r.id).first()
    if not b:
        return {"bien_id": None, "visites_360": [], "modele_3d_url": None}
    medias = db.query(MediaBien).filter(MediaBien.bien_id == b.id).order_by(MediaBien.ordre, MediaBien.id).all()
    return {
        "bien_id": b.id,
        "visites_360": [{"id": m.id, "url": m.url, "piece": m.piece, "liens": m.liens or []}
                        for m in medias if m.type == "visite_360"],
        "modele_3d_url": b.modele_3d_url or next((m.url for m in medias if m.type == "modele_3d"), None),
    }

@router.post("/")
def create_residence(
    request: Request,
    titre: str = Form(...),
    description: Optional[str] = Form(None),
    adresse: str = Form(...),
    ville: str = Form("Abidjan"),
    latitude: float = Form(...),
    longitude: float = Form(...),
    type_logement: str = Form(...),
    prix_par_nuit: float = Form(...),
    capacite: int = Form(1),
    nb_chambres: int = Form(1),
    nb_salles_bain: int = Form(1),
    superficie: Optional[float] = Form(None),
    equipements: Optional[str] = Form("[]"),
    devise: str = Form("XOF"),
    photo_facade: UploadFile = File(...),
    photos_supplementaires: Optional[List[UploadFile]] = File(None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    limiter(db, request, "residence", f"user-{current_user.id}")
    noter(db, "residence", None, f"user-{current_user.id}")
    # Passer automatiquement en propriétaire si usager
    if current_user.role == "usager":
        current_user.role = "proprietaire"
        db.commit()
    elif current_user.role not in ["proprietaire","admin"]:
        raise HTTPException(403, "Accès refusé")
    if not (0 < prix_par_nuit <= 100_000_000):
        raise HTTPException(400, "Le prix doit être positif")
    devise = verifier_devise(devise)
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise HTTPException(400, "Coordonnées GPS invalides")
    if not titre.strip() or len(titre) > 150 or len(adresse) > 300 or len(description or "") > 5000:
        raise HTTPException(400, "Titre (150 car.), adresse (300) ou description (5000) invalide")
    if not (1 <= capacite <= 100 and 0 <= nb_chambres <= 100 and 0 <= nb_salles_bain <= 100):
        raise HTTPException(400, "Capacité ou nombre de pièces invalide")

    facade_url = save_file(photo_facade, "photos")
    photos_urls = []
    if photos_supplementaires:
        for p in photos_supplementaires:
            if p.filename:
                photos_urls.append(save_file(p, "photos"))

    try:
        equip_list = json.loads(equipements or "[]")
    except:
        equip_list = []

    r = Residence(
        titre=titre, description=description, adresse=adresse,
        ville=ville,
        latitude=latitude, longitude=longitude,
        type_logement=type_logement, prix_par_nuit=Decimal(str(prix_par_nuit)), devise=devise,
        capacite=capacite, nb_chambres=nb_chambres,
        nb_salles_bain=nb_salles_bain, superficie=superficie,
        equipements=equip_list, disponible=True,
        photo_facade_url=facade_url,
        photos_supplementaires=photos_urls,
        proprietaire_id=current_user.id,
        note_moyenne=0.0, nb_avis=0
    )
    db.add(r); db.commit(); db.refresh(r)
    # Transition vers le modèle « bien » : chaque résidence a son bien (même annonce)
    from modules.biens.services import bien_depuis_residence
    bien_depuis_residence(db, r)
    result = res_to_dict(r)
    result['user_role'] = current_user.role  # Retourner le nouveau rôle
    return result

@router.put("/{residence_id}")
def update_residence(
    residence_id: int,
    titre: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    prix_par_nuit: Optional[float] = Form(None),
    disponible: Optional[bool] = Form(None),
    equipements: Optional[str] = Form(None),
    adresse: Optional[str] = Form(None),
    ville: Optional[str] = Form(None),
    type_logement: Optional[str] = Form(None),
    capacite: Optional[int] = Form(None),
    nb_chambres: Optional[int] = Form(None),
    nb_salles_bain: Optional[int] = Form(None),
    superficie: Optional[float] = Form(None),
    frais_menage: Optional[float] = Form(None),
    sejour_min_nuits: Optional[int] = Form(None),
    reduction_semaine_pct: Optional[int] = Form(None),
    reduction_mois_pct: Optional[int] = Form(None),
    reservation_instantanee: Optional[bool] = Form(None),
    politique_annulation: Optional[str] = Form(None),
    heure_arrivee: Optional[str] = Form(None),
    heure_depart: Optional[str] = Form(None),
    regles: Optional[str] = Form(None),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    r = db.query(Residence).filter(Residence.id == residence_id).first()
    if not r: raise HTTPException(404, "Résidence introuvable")
    if r.proprietaire_id != current_user.id and current_user.role != "admin":
        raise HTTPException(403, "Non autorisé")
    if titre:
        if len(titre) > 150:
            raise HTTPException(400, "Titre trop long (150 caractères)")
        r.titre = titre
    if description:
        if len(description) > 5000:
            raise HTTPException(400, "Description trop longue (5000 caractères)")
        r.description = description
    if prix_par_nuit is not None:
        if not (0 < prix_par_nuit <= 100_000_000):
            raise HTTPException(400, "Le prix doit être positif")
        r.prix_par_nuit = Decimal(str(prix_par_nuit))
    if disponible is not None: r.disponible = disponible
    if equipements:
        try: r.equipements = json.loads(equipements)
        except: pass
    if adresse is not None:
        if not adresse.strip() or len(adresse) > 300:
            raise HTTPException(400, "Adresse invalide (300 caractères)")
        r.adresse = adresse.strip()
    if ville is not None and ville.strip():
        r.ville = ville.strip()[:100]
    if type_logement is not None and type_logement.strip():
        r.type_logement = type_logement.strip()[:50]
    if capacite is not None:
        if not 1 <= capacite <= 100:
            raise HTTPException(400, "Capacité invalide")
        r.capacite = capacite
    for champ, val in (("nb_chambres", nb_chambres), ("nb_salles_bain", nb_salles_bain)):
        if val is not None:
            if not 0 <= val <= 100:
                raise HTTPException(400, "Nombre de pièces invalide")
            setattr(r, champ, val)
    if superficie is not None:
        if not 0 <= superficie <= 100000:
            raise HTTPException(400, "Superficie invalide")
        r.superficie = superficie
    if frais_menage is not None:
        if not 0 <= frais_menage <= 10_000_000:
            raise HTTPException(400, "Frais de ménage invalides")
        r.frais_menage = Decimal(str(frais_menage))
    if sejour_min_nuits is not None:
        if not 1 <= sejour_min_nuits <= 365:
            raise HTTPException(400, "Séjour minimum : entre 1 et 365 nuits")
        r.sejour_min_nuits = sejour_min_nuits
    for champ, val in (("reduction_semaine_pct", reduction_semaine_pct), ("reduction_mois_pct", reduction_mois_pct)):
        if val is not None:
            if not 0 <= val <= 90:
                raise HTTPException(400, "Réduction : entre 0 et 90 %")
            setattr(r, champ, val)
    if reservation_instantanee is not None:
        r.reservation_instantanee = reservation_instantanee
    if politique_annulation is not None:
        if politique_annulation not in POLITIQUES:
            raise HTTPException(400, "Conditions d'annulation : flexible, moderee ou stricte")
        r.politique_annulation = politique_annulation
    for champ, val in (("heure_arrivee", heure_arrivee), ("heure_depart", heure_depart)):
        if val is not None:
            import re as _re
            if not _re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", val):
                raise HTTPException(400, "Heure au format HH:MM")
            setattr(r, champ, val)
    if regles is not None:
        if len(regles) > 3000:
            raise HTTPException(400, "Règlement intérieur trop long (3000 caractères)")
        r.regles = regles.strip() or None
    # La fiche « bien » liée (même annonce) suit les modifications
    from modules.biens.models import Bien
    b = db.query(Bien).filter(Bien.residence_id == r.id).first()
    if b:
        b.titre, b.description, b.prix_nuit = r.titre, r.description, r.prix_par_nuit
        b.adresse, b.ville, b.nb_chambres, b.nb_salles_eau, b.surface_batie_m2 = r.adresse, r.ville, r.nb_chambres, r.nb_salles_bain, r.superficie
        b.equipements = r.equipements
        if not r.archived_at and b.statut in ("disponible", "indisponible"):
            b.statut = "disponible" if r.disponible else "indisponible"
    db.commit(); db.refresh(r)
    journaliser(db, current_user, "residence.modifiee", "residence", r.id, {"titre": r.titre})
    return res_to_dict(r)

@router.delete("/{residence_id}")
def delete_residence(residence_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    r = db.query(Residence).filter(Residence.id == residence_id).first()
    if not r: raise HTTPException(404, "Résidence introuvable")
    if r.proprietaire_id != current_user.id and current_user.role != "admin":
        raise HTTPException(403, "Non autorisé")
    from models.reservation import Reservation, Avis
    a_historique = db.query(Reservation).filter(Reservation.residence_id == r.id).first() or \
        db.query(Avis).filter(Avis.residence_id == r.id).first()
    if a_historique:
        # Réservations / avis liés : on archive (retirée de la recherche) au lieu d'effacer l'historique.
        r.archived_at = datetime.now(timezone.utc)
        r.disponible = False
        from modules.biens.models import Bien
        db.query(Bien).filter(Bien.residence_id == r.id).update(
            {"archived_at": r.archived_at, "statut": "indisponible"}, synchronize_session=False)
        db.commit()
        journaliser(db, current_user, "residence.archivee", "residence", r.id, {"titre": r.titre})
        return {"message": "Résidence retirée de la recherche (historique conservé)", "archive": True}
    from models.user import Favori
    from modules.biens.models import Bien, MediaBien, DocumentBien, Mandat
    db.query(Favori).filter(Favori.residence_id == r.id).delete(synchronize_session=False)
    bien = db.query(Bien).filter(Bien.residence_id == r.id).first()
    if bien:
        if db.query(DocumentBien).filter(DocumentBien.bien_id == bien.id).first() or \
                db.query(Mandat).filter(Mandat.bien_id == bien.id).first():
            # Le bien a un dossier (documents, mandat) : il est conservé, détaché et archivé.
            bien.residence_id, bien.archived_at = None, datetime.now(timezone.utc)
        else:
            db.query(MediaBien).filter(MediaBien.bien_id == bien.id).delete(synchronize_session=False)
            db.delete(bien)
        db.flush()
    rid, titre = r.id, r.titre
    db.delete(r)
    db.commit()
    journaliser(db, current_user, "residence.supprimee", "residence", rid, {"titre": titre})
    return {"message": "Résidence supprimée", "archive": False}

@router.get("/{residence_id}/dates-reservees")
def dates_reservees(residence_id: int, db: Session = Depends(get_db)):
    """Retourne les périodes réservées pour une résidence (pour bloquer le calendrier)"""
    # Réservations actives + dates bloquées par l'hôte + dates prises sur une autre plateforme (iCal) :
    # le voyageur voit seulement « indisponible », jamais le motif.
    return [{"debut": d1.isoformat(), "fin": d2.isoformat()} for d1, d2, _ in sejours.periodes_occupees(db, residence_id)]


@router.get("/{residence_id}/devis")
def devis(residence_id: int, date_debut: date, date_fin: date, nb_personnes: int = Query(1, ge=1, le=100),
          db: Session = Depends(get_db)):
    """Détail du prix AVANT de réserver (le même calcul que la réservation)."""
    r = db.query(Residence).filter(Residence.id == residence_id, Residence.archived_at.is_(None)).first()
    if not r:
        raise HTTPException(404, "Résidence introuvable")
    d = sejours.devis(r, date_debut, date_fin, nb_personnes)
    d["disponible"] = bool(r.disponible) and sejours.libre(db, r.id, date_debut, date_fin)
    d["reservation_instantanee"] = bool(r.reservation_instantanee)
    return d


def _ma_residence(db: Session, residence_id: int, user: User) -> Residence:
    r = db.query(Residence).filter(Residence.id == residence_id).first()
    if not r:
        raise HTTPException(404, "Résidence introuvable")
    if r.proprietaire_id != user.id and user.role != "admin":
        raise HTTPException(403, "Non autorisé")
    return r


class IndispoIn(BaseModel):
    date_debut: date
    date_fin: date
    motif: Optional[str] = Field(None, max_length=200)


@router.get("/{residence_id}/calendrier")
def calendrier_hote(residence_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Vue de l'hôte : réservations, dates bloquées, calendrier importé, lien iCal à donner aux autres plateformes."""
    from models.reservation import Reservation, Indisponibilite
    r = _ma_residence(db, residence_id, current_user)
    resas = db.query(Reservation).filter(Reservation.residence_id == r.id, Reservation.statut.in_(sejours.STATUTS_ACTIFS),
                                         Reservation.date_fin >= datetime.now()).order_by(Reservation.date_debut).all()
    blocs = db.query(Indisponibilite).filter(Indisponibilite.residence_id == r.id, Indisponibilite.date_fin > date.today())\
        .order_by(Indisponibilite.date_debut).all()
    return {
        "reservations": [{"id": x.id, "debut": x.date_debut.date().isoformat(), "fin": x.date_fin.date().isoformat(),
                          "statut": x.statut, "nb_personnes": x.nb_personnes} for x in resas],
        "indisponibilites": [{"id": b.id, "debut": b.date_debut.isoformat(), "fin": b.date_fin.isoformat(),
                              "motif": b.motif, "source": b.source} for b in blocs],
        "ical_export": f"/api/residences/{r.id}/calendrier.ics?jeton={sejours.jeton_ical(r.id)}",
        "ical_import_url": r.ical_import_url, "ical_synchro_le": r.ical_synchro_le.isoformat() if r.ical_synchro_le else None,
        "ical_erreur": r.ical_erreur,
    }


@router.post("/{residence_id}/indisponibilites")
def bloquer(residence_id: int, data: IndispoIn, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    from models.reservation import Indisponibilite
    r = _ma_residence(db, residence_id, current_user)
    if data.date_fin <= data.date_debut:
        raise HTTPException(400, "La date de fin doit suivre la date de début")
    if (data.date_fin - data.date_debut).days > 730:
        raise HTTPException(400, "Période trop longue (2 ans au plus)")
    b = Indisponibilite(residence_id=r.id, date_debut=data.date_debut, date_fin=data.date_fin,
                        motif=(data.motif or "").strip() or None, source="hote")
    db.add(b)
    db.commit()
    return {"id": b.id, "debut": b.date_debut.isoformat(), "fin": b.date_fin.isoformat(), "motif": b.motif}


@router.delete("/{residence_id}/indisponibilites/{indispo_id}")
def debloquer(residence_id: int, indispo_id: int, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    from models.reservation import Indisponibilite
    r = _ma_residence(db, residence_id, current_user)
    n = db.query(Indisponibilite).filter(Indisponibilite.id == indispo_id, Indisponibilite.residence_id == r.id,
                                         Indisponibilite.source == "hote").delete(synchronize_session=False)
    if not n:
        raise HTTPException(404, "Période introuvable (les dates importées d'une autre plateforme se gèrent là-bas)")
    db.commit()
    return {"message": "Dates débloquées"}


@router.get("/{residence_id}/calendrier.ics")
def calendrier_ics(residence_id: int, jeton: str, db: Session = Depends(get_db)):
    """Calendrier à coller dans Airbnb, Booking… (lien secret : il ne contient que des dates « occupé »)."""
    import hmac as _hmac
    r = db.query(Residence).filter(Residence.id == residence_id).first()
    if not r or not _hmac.compare_digest(jeton, sejours.jeton_ical(residence_id)):
        raise HTTPException(404, "Calendrier introuvable")
    return Response(sejours.export_ical(db, r), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": f'inline; filename="rezi-{r.id}.ics"'})


class IcalIn(BaseModel):
    url: Optional[str] = Field(None, max_length=500)


@router.put("/{residence_id}/ical-import")
def ical_import(residence_id: int, data: IcalIn, current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Lien iCal d'une autre plateforme : ses réservations bloquent les dates ici (synchronisé chaque heure)."""
    from models.reservation import Indisponibilite
    r = _ma_residence(db, residence_id, current_user)
    if not data.url:
        r.ical_import_url, r.ical_erreur = None, None
        db.query(Indisponibilite).filter(Indisponibilite.residence_id == r.id, Indisponibilite.source == "ical")\
            .delete(synchronize_session=False)
        db.commit()
        return {"message": "Synchronisation arrêtée", "importees": 0}
    try:
        r.ical_import_url = sejours.verifier_url_ical(data.url)
    except ValueError as e:
        raise HTTPException(400, f"Lien refusé : {e}")
    db.commit()
    n = sejours.synchroniser_ical(db, r)
    if r.ical_erreur:
        raise HTTPException(400, f"Calendrier non lu : {r.ical_erreur}")
    return {"message": "Calendrier synchronisé", "importees": n}


@router.post("/{residence_id}/photos")
def ajouter_photo(
    residence_id: int,
    photo: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    res = db.query(Residence).filter(Residence.id == residence_id).first()
    if not res: raise HTTPException(404, "Résidence introuvable")
    if res.proprietaire_id != current_user.id and current_user.role != "admin":
        raise HTTPException(403, "Non autorisé")
    url = save_file(photo, "photos")
    photos = res.photos_supplementaires or []
    photos.append(url)
    res.photos_supplementaires = photos
    db.commit(); db.refresh(res)
    return {"photos": res.photos_supplementaires}

@router.delete("/{residence_id}/photos")
def supprimer_photo(
    residence_id: int,
    photo_url: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    res = db.query(Residence).filter(Residence.id == residence_id).first()
    if not res: raise HTTPException(404, "Résidence introuvable")
    if res.proprietaire_id != current_user.id and current_user.role != "admin":
        raise HTTPException(403, "Non autorisé")
    photos = [p for p in (res.photos_supplementaires or []) if p != photo_url]
    res.photos_supplementaires = photos
    db.commit()
    return {"photos": photos}

@router.put("/{residence_id}/equipements")
def modifier_equipements(
    residence_id: int,
    equipements: str = Form(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    res = db.query(Residence).filter(Residence.id == residence_id).first()
    if not res: raise HTTPException(404, "Résidence introuvable")
    if res.proprietaire_id != current_user.id and current_user.role != "admin":
        raise HTTPException(403, "Non autorisé")
    try: equip_list = json.loads(equipements)
    except: equip_list = []
    res.equipements = equip_list
    db.commit(); db.refresh(res)
    return res_to_dict(res)


# ══ AVIS (chemins utilisés par le site et l'application) ══
from routers.reservations import AvisCreate, lister_avis, publier_avis  # noqa: E402


@router.get("/{residence_id}/avis")
def avis_residence(residence_id: int, db: Session = Depends(get_db)):
    return lister_avis(residence_id, db)


@router.post("/{residence_id}/avis")
def publier_avis_residence(residence_id: int, data: AvisCreate,
                           current_user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    return publier_avis(residence_id, data, current_user, db)
