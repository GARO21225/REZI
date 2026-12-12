"""Couches SIG : zones (polygones) et points d'intérêt. Uniquement des données IMPORTÉES
(relevés, exports OpenStreetMap, plans d'urbanisme…) avec leur source : jamais inventées."""
from geoalchemy2 import Geography
from sqlalchemy import Column, Integer, String, DateTime, JSON, ForeignKey, Index
from sqlalchemy.sql import func

from database import Base

TYPES_ZONE = ("quartier", "commune", "zone_inondable", "zone_lotie", "zone_non_aedificandi", "zone_commerciale",
              "perimetre_projet", "autre")
CATEGORIES_POI = ("ecole", "sante", "commerce", "marche", "transport", "lieu_culte", "banque", "loisirs",
                  "administration", "securite", "quartier", "autre")


class ZoneGeo(Base):
    __tablename__ = "zones_geo"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"))   # vide = couche publique (admin REZI)
    nom = Column(String(200), nullable=False)
    type = Column(String(30), nullable=False)
    source = Column(String(300), nullable=False)
    proprietes = Column(JSON)
    geom = Column(Geography("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=False)
    importe_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("idx_zones_geo_geom", "geom", postgresql_using="gist"),
                      Index("ix_zones_geo_type", "type"))


class PointInteret(Base):
    __tablename__ = "points_interet"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"))
    nom = Column(String(200), nullable=False)
    categorie = Column(String(30), nullable=False)
    source = Column(String(300), nullable=False)
    proprietes = Column(JSON)
    geom = Column(Geography("POINT", srid=4326, spatial_index=False), nullable=False)
    importe_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("idx_points_interet_geom", "geom", postgresql_using="gist"),
                      Index("ix_points_interet_categorie", "categorie"))
