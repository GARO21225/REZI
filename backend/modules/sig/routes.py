"""
API SIG : /api/sig

  - import GeoJSON / KML de zones, de points d'intérêt ou de parcelles (source obligatoire) ;
  - export GeoJSON / KML des couches (biens publiés, parcelles, zones, points d'intérêt) ;
  - environnement d'un bien : zones qui le contiennent, points d'intérêt proches par catégorie ;
  - mesure de distance géodésique.
Couches publiques (organisation vide) : gérées par les admins REZI. Couches d'organisation :
gérées par ses membres habilités, visibles de ses seuls membres.
"""
import json
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from geoalchemy2 import Geography, Geometry
from sqlalchemy import cast, func, or_
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from modules.biens.models import Bien, Parcelle
from modules.biens.routes import PUBLIES, utilisateur_optionnel, _visible
from modules.organisations.acces import exiger, organisations_de, GESTION
from modules.sig.formats import kml_vers_geojson, geojson_vers_kml
from modules.sig.models import ZoneGeo, PointInteret, TYPES_ZONE, CATEGORIES_POI
from routers.auth import get_current_active_user
from services.audit import journaliser

router = APIRouter()

MAX_ENTITES_IMPORT = 5000


def _point(lat, lng):
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise HTTPException(400, "Coordonnées GPS invalides")
    return cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)


def _geog(geojson: dict, multi: bool):
    g = func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(geojson)), 4326)
    return cast(func.ST_Multi(g) if multi else g, Geography)


def _visibilite(q, modele, user, db, en_plus=None):
    """Couches publiques + celles des organisations de l'utilisateur (+ en_plus : organisation du bien consulté)."""
    orgs = set(organisations_de(db, user) if user else [])
    if en_plus:
        orgs.add(en_plus)
    return q.filter(or_(modele.organisation_id.is_(None), modele.organisation_id.in_(orgs) if orgs else False))


# ══ Import ══
@router.post("/import")
async def importer(request: Request, couche: str = Form(...), source: str = Form(..., min_length=3, max_length=300),
                   organisation_id: Optional[int] = Form(None), type_ou_categorie: Optional[str] = Form(None),
                   champ_nom: str = Form("name"), fichier: UploadFile = File(...),
                   user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """couche : zones | poi | parcelles. Fichier .geojson / .json ou .kml (WGS84)."""
    if couche not in ("zones", "poi", "parcelles"):
        raise HTTPException(400, "couche : zones, poi, parcelles")
    if organisation_id:
        exiger(db, user, organisation_id, roles=GESTION)
    elif user.role != "admin" and couche != "parcelles":
        raise HTTPException(403, "Les couches publiques sont gérées par l'administration REZI")
    contenu = await fichier.read(20 * 1024 * 1024 + 1)
    if len(contenu) > 20 * 1024 * 1024:
        raise HTTPException(413, "Fichier trop volumineux (20 Mo maximum)")
    nom_fichier = (fichier.filename or "").lower()
    if nom_fichier.endswith(".kml"):
        collection = kml_vers_geojson(contenu)
    elif nom_fichier.endswith((".geojson", ".json")):
        try:
            collection = json.loads(contenu)
        except ValueError:
            raise HTTPException(400, "GeoJSON illisible")
    else:
        raise HTTPException(400, "Formats acceptés : .geojson, .json, .kml")
    entites = collection.get("features") if isinstance(collection, dict) else None
    if not isinstance(entites, list):
        raise HTTPException(400, "Une FeatureCollection est attendue")
    if len(entites) > MAX_ENTITES_IMPORT:
        raise HTTPException(400, f"{MAX_ENTITES_IMPORT} entités au maximum par import")

    attendu = ("Point",) if couche == "poi" else ("Polygon", "MultiPolygon")
    crees, rejetees = 0, []
    for n, f in enumerate(entites):
        geom = (f or {}).get("geometry") or {}
        props = (f or {}).get("properties") or {}
        if geom.get("type") not in attendu:
            rejetees.append({"index": n, "motif": f"géométrie {geom.get('type')} (attendu : {', '.join(attendu)})"})
            continue
        nom = str(props.get(champ_nom) or props.get("nom") or props.get("name") or "").strip()[:200]
        try:
            with db.begin_nested():
                if couche == "zones":
                    t = type_ou_categorie or props.get("type") or "autre"
                    if t not in TYPES_ZONE or not nom:
                        raise ValueError("type de zone inconnu ou nom manquant")
                    db.add(ZoneGeo(organisation_id=organisation_id, nom=nom, type=t, source=source, proprietes=props,
                                   geom=_geog(geom, True), importe_par=user.id))
                elif couche == "poi":
                    c = type_ou_categorie or props.get("categorie") or "autre"
                    if c not in CATEGORIES_POI or not nom:
                        raise ValueError("catégorie inconnue ou nom manquant")
                    db.add(PointInteret(organisation_id=organisation_id, nom=nom, categorie=c, source=source,
                                        proprietes=props, geom=_geog(geom, False), importe_par=user.id))
                else:
                    db.add(Parcelle(organisation_id=organisation_id, cree_par=user.id, source_geometrie=source[:200],
                                    reference_cadastrale=props.get("reference_cadastrale") or nom or None,
                                    numero_titre_foncier=props.get("numero_titre_foncier"),
                                    commune=props.get("commune"), geom=_geog(geom, True)))
                db.flush()
            crees += 1
        except ValueError as e:
            rejetees.append({"index": n, "motif": str(e)})
        except Exception:
            rejetees.append({"index": n, "motif": "géométrie invalide"})
    db.commit()
    journaliser(db, user, "sig.import", "organisation" if organisation_id else "sig", organisation_id,
                {"couche": couche, "crees": crees, "rejetees": len(rejetees), "source": source}, request)
    return {"couche": couche, "crees": crees, "rejetees": rejetees[:100]}


# ══ Export ══
def _collection(lignes):
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": i, "geometry": json.loads(g), "properties": p} for i, g, p in lignes if g]}


@router.get("/export")
def exporter(couche: str = Query(...), format: str = "geojson", organisation_id: Optional[int] = None,
             bbox: Optional[str] = None, categories: Optional[str] = None,
             user=Depends(utilisateur_optionnel), db: Session = Depends(get_db)):
    """couche : biens | parcelles | zones | poi ; format : geojson | kml."""
    enveloppe = None
    if bbox:
        try:
            x1, y1, x2, y2 = [float(v) for v in bbox.split(",")]
        except ValueError:
            raise HTTPException(400, "bbox : minLng,minLat,maxLng,maxLat")
        enveloppe = cast(func.ST_MakeEnvelope(x1, y1, x2, y2, 4326), Geography)
    if couche == "biens":
        q = db.query(Bien.id, func.ST_AsGeoJSON(Bien.geom), Bien.reference, Bien.titre, Bien.type_bien, Bien.mode,
                     Bien.prix_vente, Bien.loyer_mensuel, Bien.prix_nuit, Bien.devise)\
            .filter(Bien.archived_at.is_(None), Bien.statut.in_(PUBLIES), Bien.geom.isnot(None))
        if enveloppe is not None:
            q = q.filter(func.ST_Intersects(Bien.geom, enveloppe))
        lignes = [(r[0], r[1], {"reference": r[2], "titre": r[3], "type_bien": r[4], "mode": r[5],
                                "prix": float(r[6] or r[7] or r[8] or 0), "devise": r[9]}) for r in q.limit(10000).all()]
    elif couche == "parcelles":
        if not user:
            raise HTTPException(401, "Connexion requise")
        orgs = organisations_de(db, user)
        q = db.query(Parcelle.id, func.ST_AsGeoJSON(Parcelle.geom), Parcelle.reference_cadastrale, Parcelle.numero_titre_foncier,
                     Parcelle.surface_m2).filter(Parcelle.geom.isnot(None))
        if user.role != "admin":
            q = q.filter(or_(Parcelle.cree_par == user.id, Parcelle.organisation_id.in_(orgs) if orgs else False))
        if enveloppe is not None:
            q = q.filter(func.ST_Intersects(Parcelle.geom, enveloppe))
        lignes = [(r[0], r[1], {"reference_cadastrale": r[2], "numero_titre_foncier": r[3],
                                "surface_m2": float(r[4]) if r[4] is not None else None}) for r in q.limit(10000).all()]
    elif couche in ("zones", "poi"):
        M = ZoneGeo if couche == "zones" else PointInteret
        attr = M.type if couche == "zones" else M.categorie
        q = _visibilite(db.query(M.id, func.ST_AsGeoJSON(M.geom), M.nom, attr, M.source), M, user, db)
        if organisation_id:
            q = q.filter(M.organisation_id == organisation_id)
        if categories:   # ex. « ecole,sante » (carte des infrastructures)
            q = q.filter(attr.in_([c.strip() for c in categories.split(",") if c.strip()]))
        elif couche != "zones":
            q = q.filter(attr != "quartier")   # noms de lieux (recherche) : pas des infrastructures
        if enveloppe is not None:
            q = q.filter(func.ST_Intersects(M.geom, enveloppe))
        lignes = [(r[0], r[1], {"nom": r[2], "type" if couche == "zones" else "categorie": r[3], "source": r[4]})
                  for r in q.limit(10000).all()]
    else:
        raise HTTPException(400, "couche : biens, parcelles, zones, poi")
    collection = _collection(lignes)
    if format == "kml":
        return Response(geojson_vers_kml(collection, f"REZI — {couche}"), media_type="application/vnd.google-earth.kml+xml",
                        headers={"Content-Disposition": f'attachment; filename="rezi-{couche}.kml"'})
    if format != "geojson":
        raise HTTPException(400, "format : geojson ou kml")
    return collection


# ══ Analyse ══
@router.get("/biens/{bien_id}/environnement")
def environnement(bien_id: int, rayon_m: int = Query(1000, ge=50, le=10000), user=Depends(utilisateur_optionnel),
                  db: Session = Depends(get_db)):
    """Zones qui contiennent le bien et points d'intérêt dans le rayon, du plus proche au plus loin."""
    b = db.query(Bien).filter(Bien.id == bien_id).first()
    if not b or not _visible(db, user, b):
        raise HTTPException(404, "Bien introuvable")
    if b.geom is None:
        raise HTTPException(400, "Ce bien n'est pas géolocalisé")
    # Les couches importées par l'agence du bien décrivent ses annonces : visibles sur SES biens, pour tous
    zones = _visibilite(db.query(ZoneGeo.nom, ZoneGeo.type, ZoneGeo.source), ZoneGeo, user, db, b.organisation_id)\
        .filter(func.ST_Intersects(ZoneGeo.geom, b.geom)).all()
    dist = func.ST_Distance(PointInteret.geom, b.geom)
    g = cast(PointInteret.geom, Geometry)
    pois = _visibilite(db.query(PointInteret.nom, PointInteret.categorie, dist, func.ST_Y(g), func.ST_X(g), PointInteret.source),
                       PointInteret, user, db, b.organisation_id)\
        .filter(PointInteret.categorie != "quartier", func.ST_DWithin(PointInteret.geom, b.geom, rayon_m)).order_by(dist).limit(200).all()
    par_categorie = {}
    for nom, cat, d, lat, lng, src in pois:
        par_categorie.setdefault(cat, []).append({"nom": nom, "distance_m": round(d), "lat": lat, "lng": lng, "source": src})
    alertes = [z.nom for z in zones if z.type in ("zone_inondable", "zone_non_aedificandi")]
    return {
        "bien": {"id": b.id, "reference": b.reference, "latitude": b.latitude, "longitude": b.longitude},
        "rayon_m": rayon_m,
        "zones": [{"nom": z.nom, "type": z.type, "source": z.source} for z in zones],
        "alertes": alertes,
        "points_interet": par_categorie,
        "plus_proches": {cat: liste[0] for cat, liste in par_categorie.items()},
        "avertissement": "Données issues des couches importées et de leurs sources ; elles ne remplacent ni un "
                         "certificat d'urbanisme ni une vérification sur place.",
    }


@router.get("/autour")
def autour(lat: float, lng: float, rayon_m: int = Query(1500, ge=50, le=10000), db: Session = Depends(get_db)):
    """Infrastructures publiques (écoles, santé, marchés…) et zones à risque autour d'un point, du plus proche au plus loin."""
    p = _point(lat, lng)
    zones = db.query(ZoneGeo.nom, ZoneGeo.type, ZoneGeo.source).filter(ZoneGeo.organisation_id.is_(None),
                                                                        func.ST_Intersects(ZoneGeo.geom, p)).all()
    dist = func.ST_Distance(PointInteret.geom, p)
    g = cast(PointInteret.geom, Geometry)
    pois = db.query(PointInteret.nom, PointInteret.categorie, dist, func.ST_Y(g), func.ST_X(g), PointInteret.source)\
        .filter(PointInteret.organisation_id.is_(None), PointInteret.categorie != "quartier",
                func.ST_DWithin(PointInteret.geom, p, rayon_m))\
        .order_by(dist).limit(200).all()
    par_categorie = {}
    for nom, cat, d, la, lo, src in pois:
        par_categorie.setdefault(cat, []).append({"nom": nom, "distance_m": round(d), "lat": la, "lng": lo, "source": src})
    return {
        "rayon_m": rayon_m,
        "zones": [{"nom": z.nom, "type": z.type, "source": z.source} for z in zones],
        "alertes": [z.nom for z in zones if z.type in ("zone_inondable", "zone_non_aedificandi")],
        "points_interet": par_categorie,
        "plus_proches": {c: l[0] for c, l in par_categorie.items()},
        "avertissement": "Données issues des couches publiques et de leurs sources ; elles ne remplacent ni un "
                         "certificat d'urbanisme ni une vérification sur place.",
    }


@router.get("/infrastructures/etat")
def etat_infrastructures(db: Session = Depends(get_db)):
    """Combien d'infrastructures sont en base, par catégorie, et résultat du dernier import automatique."""
    import json
    import os
    from config import settings
    from modules.sig import osm
    lignes = db.query(PointInteret.categorie, func.count(PointInteret.id))\
        .filter(PointInteret.organisation_id.is_(None), PointInteret.categorie != "quartier").group_by(PointInteret.categorie).all()
    dernier = None
    try:
        with open(os.path.join(settings.UPLOAD_DIR, ".infrastructures_osm.etat.json")) as f:
            dernier = json.load(f)
    except (OSError, ValueError):
        pass
    return {"total": sum(n for _, n in lignes), "par_categorie": {c: n for c, n in lignes},
            "import_automatique": settings.INFRA_IMPORT_AUTO, "dernier_import": dernier, "source": osm.SOURCE_OSM}


_ACCENTS = ("àâäáãéèêëíìîïóòôöõúùûüçñÀÂÄÁÃÉÈÊËÍÌÎÏÓÒÔÖÕÚÙÛÜÇÑ'’-", "aaaaaeeeeiiiiooooouuuucnaaaaaeeeeiiiiooooouuuucn   ")


def _normal(col):
    """Comparaison sans casse ni accents (« Cocody » = « cocody », « Bouaké » = « bouake »)."""
    return func.translate(func.lower(col), _ACCENTS[0].lower(), _ACCENTS[1][:len(_ACCENTS[0].lower())])


def _normal_txt(t: str) -> str:
    t = t.lower()
    src, dst = _ACCENTS[0].lower(), _ACCENTS[1][:len(_ACCENTS[0].lower())]
    return "".join(dst[src.index(c)] if c in src else c for c in t)


@router.get("/recherche")
def recherche_lieux(q: str = Query(..., min_length=2, max_length=100), limit: int = Query(12, ge=1, le=30),
                    db: Session = Depends(get_db)):
    """Recherche d'un lieu dans les données de REZI : villes, communes et quartiers des annonces, puis infrastructures
    (écoles, hôpitaux, marchés… importées d'OpenStreetMap). Sans service extérieur, sans accents ni casse."""
    from models.residence import Residence
    motif = "%" + _normal_txt(q.strip()).replace("\\", "").replace("%", "").replace("_", " ") + "%"
    resultats, vus = [], set()
    # Zones habitées (quartier → commune → ville) : centre = moyenne des annonces publiées
    for col, type_ in ((Residence.quartier, "quartier"), (Residence.commune, "commune"), (Residence.ville, "ville")):
        lignes = db.query(col, func.avg(Residence.latitude), func.avg(Residence.longitude), func.count(Residence.id))\
            .filter(Residence.archived_at.is_(None), col.isnot(None), _normal(col).like(motif))\
            .group_by(col).order_by(func.count(Residence.id).desc()).limit(5).all()
        for nom, la, lo, n in lignes:
            cle = (type_, (nom or "").lower())
            if nom and la is not None and cle not in vus:
                vus.add(cle)
                resultats.append({"nom": nom, "type": type_, "lat": float(la), "lng": float(lo), "nb_logements": n, "source": "REZI"})
    g = cast(PointInteret.geom, Geometry)
    pois = db.query(PointInteret.nom, PointInteret.categorie, func.ST_Y(g), func.ST_X(g), PointInteret.source)\
        .filter(PointInteret.organisation_id.is_(None), _normal(PointInteret.nom).like(motif))\
        .order_by(func.length(PointInteret.nom)).limit(limit).all()
    for nom, cat, la, lo, src in pois:
        cle = ("lieu", (nom or "").lower())
        if cat == "quartier" and (("quartier", cle[1]) in vus or ("commune", cle[1]) in vus or ("ville", cle[1]) in vus):
            continue
        resultats.append({"nom": nom, "type": "quartier" if cat == "quartier" else "poi", "categorie": cat,
                          "lat": la, "lng": lo, "source": src})
    resultats.sort(key=lambda r: 0 if r["type"] in ("quartier", "commune", "ville") else 1)
    return resultats[:limit]


@router.get("/distance")
def distance(de: str, a: str, db: Session = Depends(get_db)):
    """Distance géodésique (mètres) entre deux points « lat,lng »."""
    try:
        (la1, lo1), (la2, lo2) = [tuple(float(x) for x in p.split(",")) for p in (de, a)]
    except ValueError:
        raise HTTPException(400, "Format attendu : de=lat,lng&a=lat,lng")
    m = db.query(func.ST_Distance(_point(la1, lo1), _point(la2, lo2))).scalar()
    return {"distance_m": round(m, 1), "distance_km": round(m / 1000, 3)}
