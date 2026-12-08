"""
Biens immobiliers (backlog P3) : Property et sa structure physique.

    Parcelle (terrain, titre foncier)          → géométrie polygone
      └─ Bâtiment                               → niveaux → lots (unités)
    Bien (Property) = ce qui est commercialisé : une villa, un appartement (= un lot),
    un terrain (= une parcelle), un immeuble entier…
    Résidence (ancien modèle, location courte durée) : chaque résidence est rattachée à un
    bien (migration 013) ; l'API historique continue de fonctionner sans changement.
"""
from geoalchemy2 import Geography
from sqlalchemy import (Column, Integer, String, Boolean, DateTime, Date, Text, JSON, Numeric, Float,
                        ForeignKey, Index, UniqueConstraint, FetchedValue)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base

TYPES_BIEN = ("appartement", "maison", "villa", "studio", "duplex", "chambre", "terrain", "bureau",
              "commerce", "entrepot", "immeuble", "hotel", "autre")
CATEGORIES = ("residentiel", "commercial", "terrain", "mixte")
MODES = ("vente", "location", "location_saisonniere", "vente_location")
STATUTS_COMMERCIAUX = ("brouillon", "disponible", "sous_mandat", "sous_offre", "en_transaction",
                       "vendu", "loue", "indisponible")
TYPES_MEDIA = ("photo", "video", "plan", "visite_360", "modele_3d")
TYPES_DOCUMENT = ("titre_foncier", "acd", "attestation_villageoise", "plan_cadastral", "permis_construire",
                  "certificat_urbanisme", "diagnostic", "reglement_copropriete", "bail", "autre")
TYPES_MANDAT = ("exclusif", "simple", "gestion_locative")


class Parcelle(Base):
    __tablename__ = "parcelles"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"))
    reference_cadastrale = Column(String(100))
    numero_titre_foncier = Column(String(100))     # TF / ACD : la vérification reste du ressort des autorités
    commune = Column(String(100))
    ville = Column(String(100))
    surface_m2 = Column(Numeric(14, 2))
    geom = Column(Geography("MULTIPOLYGON", srid=4326, spatial_index=False))
    source_geometrie = Column(String(200))         # ex. « relevé géomètre 2026-03 », « import KML »
    cree_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("idx_parcelles_geom", "geom", postgresql_using="gist"),)


class Batiment(Base):
    __tablename__ = "batiments"

    id = Column(Integer, primary_key=True)
    organisation_id = Column(Integer, ForeignKey("organisations.id"))
    parcelle_id = Column(Integer, ForeignKey("parcelles.id"))
    nom = Column(String(200), nullable=False)
    adresse = Column(String(300))
    ville = Column(String(100))
    annee_construction = Column(Integer)
    nb_niveaux = Column(Integer)
    latitude = Column(Float)
    longitude = Column(Float)
    emprise = Column(Geography("POLYGON", srid=4326, spatial_index=False))
    modele_3d_url = Column(String)                 # GLB/glTF fourni (jamais généré)
    cree_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    niveaux = relationship("Niveau", back_populates="batiment", order_by="Niveau.numero")

    __table_args__ = (Index("idx_batiments_emprise", "emprise", postgresql_using="gist"),)


class Niveau(Base):
    __tablename__ = "niveaux"

    id = Column(Integer, primary_key=True)
    batiment_id = Column(Integer, ForeignKey("batiments.id"), nullable=False)
    numero = Column(Integer, nullable=False)       # 0 = rez-de-chaussée, -1 = sous-sol
    nom = Column(String(100))
    plan_url = Column(String)

    batiment = relationship("Batiment", back_populates="niveaux")

    __table_args__ = (UniqueConstraint("batiment_id", "numero", name="uq_niveau_batiment_numero"),)


class Lot(Base):
    """Unité d'un bâtiment (appartement, bureau, local, chambre…)."""
    __tablename__ = "lots"

    id = Column(Integer, primary_key=True)
    batiment_id = Column(Integer, ForeignKey("batiments.id"), nullable=False)
    niveau_id = Column(Integer, ForeignKey("niveaux.id"))
    reference = Column(String(50), nullable=False)  # ex. « A-12 »
    type = Column(String(30))
    surface_m2 = Column(Numeric(10, 2))
    nb_pieces = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("batiment_id", "reference", name="uq_lot_batiment_reference"),)


class Bien(Base):
    __tablename__ = "biens"

    id = Column(Integer, primary_key=True)
    reference = Column(String(30), nullable=False, unique=True)   # RZ-2026-000123
    organisation_id = Column(Integer, ForeignKey("organisations.id"))
    proprietaire_user_id = Column(Integer, ForeignKey("users.id"))  # compte du propriétaire, s'il en a un
    cree_par = Column(Integer, ForeignKey("users.id"))
    residence_id = Column(Integer, ForeignKey("residences.id"), unique=True)  # lien avec l'ancien modèle
    parcelle_id = Column(Integer, ForeignKey("parcelles.id"))
    batiment_id = Column(Integer, ForeignKey("batiments.id"))
    lot_id = Column(Integer, ForeignKey("lots.id"))

    titre = Column(String(200), nullable=False)
    description = Column(Text)
    type_bien = Column(String(30), nullable=False)
    categorie = Column(String(20), nullable=False, default="residentiel")
    mode = Column(String(30), nullable=False, default="vente")
    statut = Column(String(20), nullable=False, default="brouillon")
    luxe = Column(Boolean, nullable=False, default=False, server_default="false")   # vitrine REZI Luxury 360

    prix_vente = Column(Numeric(16, 2))
    loyer_mensuel = Column(Numeric(14, 2))
    prix_nuit = Column(Numeric(14, 2))
    devise = Column(String(3), nullable=False, default="XOF", server_default="XOF")

    surface_terrain_m2 = Column(Numeric(14, 2))
    surface_batie_m2 = Column(Numeric(12, 2))
    nb_pieces = Column(Integer)
    nb_chambres = Column(Integer)
    nb_salles_eau = Column(Integer)
    equipements = Column(JSON)

    adresse = Column(String(300))
    ville = Column(String(100))
    commune = Column(String(100))
    quartier = Column(String(100))
    latitude = Column(Float)
    longitude = Column(Float)
    geom = Column(Geography("POINT", srid=4326, spatial_index=False),
                  server_default=FetchedValue(), server_onupdate=FetchedValue())

    video_url = Column(String)
    visite_360_url = Column(String)
    modele_3d_url = Column(String)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    archived_at = Column(DateTime(timezone=True))

    medias = relationship("MediaBien", back_populates="bien", order_by="MediaBien.ordre")

    __table_args__ = (
        Index("idx_biens_geom", "geom", postgresql_using="gist"),
        Index("ix_biens_organisation", "organisation_id"),
        Index("ix_biens_recherche", "statut", "mode", "type_bien"),
    )


class MediaBien(Base):
    __tablename__ = "medias_bien"

    id = Column(Integer, primary_key=True)
    bien_id = Column(Integer, ForeignKey("biens.id"), nullable=False)
    type = Column(String(20), nullable=False)
    url = Column(String, nullable=False)
    titre = Column(String(200))
    piece = Column(String(100))       # « Salon », « Chambre 1 »… (visites et présentations)
    # Visite 360 à plusieurs pièces : passages placés dans le panorama vers une autre visite du bien
    # [{"vers": id_media, "yaw": -180..180, "pitch": -90..90, "texte": "Cuisine"}]
    liens = Column(JSON)
    ordre = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    bien = relationship("Bien", back_populates="medias")

    __table_args__ = (Index("ix_medias_bien", "bien_id"),)


class DocumentBien(Base):
    """Document du dossier d'un bien (titre foncier, plans…). Fichier PRIVÉ, servi seulement
    aux personnes habilitées (jamais sous /uploads public)."""
    __tablename__ = "documents_bien"

    id = Column(Integer, primary_key=True)
    bien_id = Column(Integer, ForeignKey("biens.id"), nullable=False)
    type = Column(String(40), nullable=False)
    nom = Column(String(200), nullable=False)
    chemin = Column(String, nullable=False)          # chemin interne du fichier
    taille = Column(Integer)
    public = Column(Boolean, nullable=False, default=False, server_default="false")  # ex. plan publiable
    depose_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_documents_bien", "bien_id"),)


class Mandat(Base):
    __tablename__ = "mandats"

    id = Column(Integer, primary_key=True)
    bien_id = Column(Integer, ForeignKey("biens.id"), nullable=False)
    organisation_id = Column(Integer, ForeignKey("organisations.id"), nullable=False)
    type = Column(String(20), nullable=False)
    numero = Column(String(50))
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date)
    commission_pct = Column(Numeric(5, 2))
    statut = Column(String(20), nullable=False, default="actif")   # actif | termine | resilie
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_mandats_bien", "bien_id"),)
