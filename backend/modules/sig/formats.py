"""Conversion KML ↔ GeoJSON (sans dépendance lourde). Le KML est lu avec defusedxml :
pas d'entités externes ni de « bombes » XML."""
from xml.sax.saxutils import escape

from defusedxml import ElementTree as ET
from fastapi import HTTPException

NS = "{http://www.opengis.net/kml/2.2}"


def _coords(texte):
    pts = []
    for bloc in (texte or "").split():
        parts = bloc.split(",")
        if len(parts) >= 2:
            pts.append([float(parts[0]), float(parts[1])])
    return pts


def _anneau(el):
    c = el.find(f".//{NS}coordinates")
    return _coords(c.text if c is not None else "")


def _geometrie(el):
    tag = el.tag.replace(NS, "")
    if tag == "Point":
        p = _coords(el.find(f"{NS}coordinates").text)
        return {"type": "Point", "coordinates": p[0]}
    if tag == "Polygon":
        ext = _anneau(el.find(f"{NS}outerBoundaryIs"))
        trous = [_anneau(i) for i in el.findall(f"{NS}innerBoundaryIs")]
        return {"type": "Polygon", "coordinates": [ext, *trous]}
    if tag == "MultiGeometry":
        geoms = [_geometrie(g) for g in el if g.tag.replace(NS, "") in ("Point", "Polygon")]
        polys = [g["coordinates"] for g in geoms if g["type"] == "Polygon"]
        if polys:
            return {"type": "MultiPolygon", "coordinates": polys}
        if geoms:
            return geoms[0]
    return None


def kml_vers_geojson(contenu: bytes) -> dict:
    try:
        racine = ET.fromstring(contenu)
    except Exception:
        raise HTTPException(400, "Fichier KML illisible")
    entites = []
    for pm in racine.iter(f"{NS}Placemark"):
        geom = None
        for enfant in pm:
            if enfant.tag.replace(NS, "") in ("Point", "Polygon", "MultiGeometry"):
                geom = _geometrie(enfant)
                break
        if not geom:
            continue
        nom = pm.find(f"{NS}name")
        props = {"name": nom.text.strip() if nom is not None and nom.text else None}
        for d in pm.iter(f"{NS}Data"):
            v = d.find(f"{NS}value")
            props[d.get("name")] = v.text if v is not None else None
        entites.append({"type": "Feature", "geometry": geom, "properties": props})
    return {"type": "FeatureCollection", "features": entites}


def _kml_coords(anneau):
    return " ".join(f"{x},{y}" for x, y, *_ in anneau)


def _kml_geom(g):
    t = g["type"]
    if t == "Point":
        return f"<Point><coordinates>{g['coordinates'][0]},{g['coordinates'][1]}</coordinates></Point>"
    if t == "Polygon":
        ext, *trous = g["coordinates"]
        inner = "".join(f"<innerBoundaryIs><LinearRing><coordinates>{_kml_coords(r)}</coordinates></LinearRing></innerBoundaryIs>" for r in trous)
        return (f"<Polygon><outerBoundaryIs><LinearRing><coordinates>{_kml_coords(ext)}</coordinates></LinearRing>"
                f"</outerBoundaryIs>{inner}</Polygon>")
    if t == "MultiPolygon":
        return "<MultiGeometry>" + "".join(_kml_geom({"type": "Polygon", "coordinates": p}) for p in g["coordinates"]) + "</MultiGeometry>"
    return ""


def geojson_vers_kml(collection: dict, nom: str = "REZI") -> str:
    places = []
    for f in collection.get("features", []):
        props = f.get("properties") or {}
        titre = props.get("nom") or props.get("titre") or props.get("name") or ""
        donnees = "".join(f'<Data name="{escape(str(k))}"><value>{escape(str(v))}</value></Data>'
                          for k, v in props.items() if v is not None)
        places.append(f"<Placemark><name>{escape(str(titre))}</name><ExtendedData>{donnees}</ExtendedData>{_kml_geom(f['geometry'])}</Placemark>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f"<name>{escape(nom)}</name>{''.join(places)}</Document></kml>")
