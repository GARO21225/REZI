from geoalchemy2 import Geography
from sqlalchemy import Column, Integer, String, Float, Numeric, Boolean, DateTime, Text, JSON, ForeignKey, Index, FetchedValue
from sqlalchemy.sql import func
from database import Base

class Residence(Base):
    __tablename__ = "residences"
    id = Column(Integer, primary_key=True, index=True)
    proprietaire_id = Column(Integer, ForeignKey("users.id"))
    titre = Column(String, nullable=False)
    adresse = Column(String)
    ville = Column(String)
    commune = Column(String)
    quartier = Column(String)
    latitude = Column(Float)
    longitude = Column(Float)
    type_logement = Column(String)
    prix_par_nuit = Column(Numeric(14, 2))
    devise = Column(String(3), nullable=False, default="XOF", server_default="XOF")
    capacite = Column(Integer)
    nb_chambres = Column(Integer)
    nb_salles_bain = Column(Integer)
    superficie = Column(Float)
    description = Column(Text)
    equipements = Column(JSON)
    disponible = Column(Boolean, default=True)
    photo_facade_url = Column(String)
    photos_supplementaires = Column(JSON)
    note_moyenne = Column(Float, default=0)
    nb_avis = Column(Integer, default=0)
    # Tarification et règles du séjour (migration 025)
    frais_menage = Column(Numeric(14, 2), nullable=False, default=0, server_default="0")
    sejour_min_nuits = Column(Integer, nullable=False, default=1, server_default="1")
    reduction_semaine_pct = Column(Integer, nullable=False, default=0, server_default="0")   # 7 nuits et plus
    reduction_mois_pct = Column(Integer, nullable=False, default=0, server_default="0")      # 28 nuits et plus
    reservation_instantanee = Column(Boolean, nullable=False, default=False, server_default="false")
    politique_annulation = Column(String(20), nullable=False, default="moderee", server_default="moderee")
    heure_arrivee = Column(String(5), nullable=False, default="14:00", server_default="14:00")
    heure_depart = Column(String(5), nullable=False, default="11:00", server_default="11:00")
    regles = Column(Text)
    ical_import_url = Column(String(500))         # calendrier d'une autre plateforme (Airbnb, Booking…)
    ical_synchro_le = Column(DateTime(timezone=True))
    ical_erreur = Column(String(300))
    # Retirée de la recherche (historique conservé) au lieu d'être supprimée
    archived_at = Column(DateTime(timezone=True))
    # Position PostGIS, calculée en base depuis latitude/longitude (déclencheur, migration 010) :
    # jamais écrite par l'application.
    geom = Column(Geography("POINT", srid=4326, spatial_index=False),
                  server_default=FetchedValue(), server_onupdate=FetchedValue())

    __table_args__ = (Index("idx_residences_geom", "geom", postgresql_using="gist"),)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
