"""
Infrastructures réelles (écoles, santé, marchés, banques, lieux de culte, sécurité, administration, transports,
loisirs) issues d'OpenStreetMap pour la Côte d'Ivoire, importées comme couche PUBLIQUE de points d'intérêt.

Données © contributeurs OpenStreetMap, licence ODbL : la source est enregistrée sur chaque point et affichée.
Rien n'est inventé ; un point sans coordonnées ou hors des catégories retenues est ignoré.
Ré-exécutable : un objet OSM déjà importé (même « node/123 ») n'est jamais ajouté deux fois.
"""
from typing import Iterable, Optional

from geoalchemy2 import Geography
from sqlalchemy import cast, func
from sqlalchemy.orm import Session

from modules.sig.models import PointInteret

SOURCE_OSM = "© contributeurs OpenStreetMap (ODbL)"
OVERPASS = "https://overpass-api.de/api/interpreter"

# Côte d'Ivoire entière (zone administrative ISO 3166-1 « CI »)
REQUETE_CI = """[out:json][timeout:900];
area["ISO3166-1"="CI"][admin_level=2]->.ci;
(
  nwr["amenity"~"^(school|college|university|kindergarten|hospital|clinic|doctors|pharmacy|marketplace|bank|place_of_worship|police|fire_station|townhall|bus_station)$"](area.ci);
  nwr["healthcare"~"^(hospital|clinic|centre|doctor|pharmacy|laboratory)$"](area.ci);
  nwr["shop"~"^(supermarket|mall)$"](area.ci);
  nwr["public_transport"="station"](area.ci);
  nwr["leisure"~"^(park|sports_centre|stadium)$"](area.ci);
  node["place"~"^(city|town|village|suburb|quarter|neighbourhood)$"]["name"](area.ci);
);
out center tags;"""

# (clé OSM, valeur) → (catégorie REZI, libellé si l'objet n'a pas de nom)
CORRESPONDANCES = {
    ("amenity", "school"): ("ecole", "École"), ("amenity", "college"): ("ecole", "Collège / lycée"),
    ("amenity", "university"): ("ecole", "Université"), ("amenity", "kindergarten"): ("ecole", "École maternelle"),
    ("amenity", "hospital"): ("sante", "Hôpital"), ("amenity", "clinic"): ("sante", "Clinique / centre de santé"),
    ("amenity", "doctors"): ("sante", "Cabinet médical"), ("amenity", "pharmacy"): ("sante", "Pharmacie"),
    ("healthcare", "hospital"): ("sante", "Hôpital"), ("healthcare", "clinic"): ("sante", "Clinique / centre de santé"),
    ("healthcare", "centre"): ("sante", "Centre de santé"), ("healthcare", "doctor"): ("sante", "Cabinet médical"),
    ("healthcare", "pharmacy"): ("sante", "Pharmacie"), ("healthcare", "laboratory"): ("sante", "Laboratoire d'analyses"),
    ("amenity", "marketplace"): ("marche", "Marché"),
    ("shop", "supermarket"): ("commerce", "Supermarché"), ("shop", "mall"): ("commerce", "Centre commercial"),
    ("amenity", "bank"): ("banque", "Banque"),
    ("amenity", "place_of_worship"): ("lieu_culte", "Lieu de culte"),
    ("amenity", "police"): ("securite", "Police / gendarmerie"), ("amenity", "fire_station"): ("securite", "Sapeurs-pompiers"),
    ("amenity", "townhall"): ("administration", "Mairie"),
    ("amenity", "bus_station"): ("transport", "Gare routière"), ("public_transport", "station"): ("transport", "Gare / station"),
    ("leisure", "park"): ("loisirs", "Parc"), ("leisure", "sports_centre"): ("loisirs", "Centre sportif"),
    ("leisure", "stadium"): ("loisirs", "Stade"),
    # Lieux habités : servent à la recherche « Riviera », « Yopougon », « Bingerville »… (pas affichés comme infrastructures)
    ("place", "city"): ("quartier", "Ville"), ("place", "town"): ("quartier", "Ville"),
    ("place", "village"): ("quartier", "Village"), ("place", "suburb"): ("quartier", "Quartier"),
    ("place", "quarter"): ("quartier", "Quartier"), ("place", "neighbourhood"): ("quartier", "Quartier"),
}
ORDRE_CLES = ("amenity", "healthcare", "shop", "public_transport", "leisure", "place")


def convertir(element: dict) -> Optional[dict]:
    """Élément Overpass (node / way / relation avec « center ») → point REZI, ou None s'il n'est pas retenu."""
    tags = element.get("tags") or {}
    trouve = next(((k, tags[k]) for k in ORDRE_CLES if (k, tags.get(k)) in CORRESPONDANCES), None)
    if not trouve:
        return None
    lat = element.get("lat", (element.get("center") or {}).get("lat"))
    lon = element.get("lon", (element.get("center") or {}).get("lon"))
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    categorie, libelle = CORRESPONDANCES[trouve]
    if trouve[0] == "place" and not (tags.get("name:fr") or tags.get("name")):
        return None
    nom = (tags.get("name:fr") or tags.get("name") or libelle).strip()[:200]
    return {"osm": f"{element.get('type')}/{element.get('id')}", "categorie": categorie, "nom": nom,
            "lat": float(lat), "lng": float(lon), "type": trouve[1], "libelle": libelle}


def importer(db: Session, elements: Iterable[dict]) -> dict:
    """Ajoute les points absents ; renvoie {"ajoutes", "deja_presents", "ignores"}."""
    deja = {(p or {}).get("osm") for (p,) in db.query(PointInteret.proprietes)
            .filter(PointInteret.source == SOURCE_OSM, PointInteret.organisation_id.is_(None)).all()}
    ajoutes = presents = ignores = 0
    for el in elements:
        p = convertir(el)
        if not p:
            ignores += 1
            continue
        if p["osm"] in deja:
            presents += 1
            continue
        db.add(PointInteret(organisation_id=None, nom=p["nom"], categorie=p["categorie"], source=SOURCE_OSM,
                            proprietes={"osm": p["osm"], "type": p["type"], "libelle": p["libelle"]},
                            geom=cast(func.ST_SetSRID(func.ST_MakePoint(p["lng"], p["lat"]), 4326), Geography)))
        deja.add(p["osm"])
        ajoutes += 1
        if ajoutes % 2000 == 0:
            db.flush()
    db.commit()
    return {"ajoutes": ajoutes, "deja_presents": presents, "ignores": ignores}


# Serveurs Overpass publics : le premier refuse parfois les grosses requêtes (429 / 504) ; on essaie le suivant.
SERVEURS_OVERPASS = (OVERPASS, "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter")


def telecharger(requete: str = REQUETE_CI, url: str = None) -> list:
    import httpx
    erreurs = []
    for adresse in ((url,) if url else SERVEURS_OVERPASS):
        try:
            r = httpx.post(adresse, data={"data": requete}, timeout=1000,
                           headers={"User-Agent": "REZI (import des infrastructures)"})
            r.raise_for_status()
            return r.json().get("elements", [])
        except Exception as e:   # serveur saturé ou injoignable : le suivant
            erreurs.append(f"{adresse} : {e}")
    raise RuntimeError("OpenStreetMap (Overpass) injoignable — " + " | ".join(erreurs))
