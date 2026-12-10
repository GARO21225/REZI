"""Transition Résidence → Bien : toute résidence publiée par l'ancienne API reçoit son bien."""
from sqlalchemy.orm import Session

from modules.biens.models import Bien, MediaBien, TYPES_BIEN


def bien_depuis_residence(db: Session, r) -> Bien:
    from modules.biens.routes import nouvelle_reference
    existant = db.query(Bien).filter(Bien.residence_id == r.id).first()
    if existant:
        return existant
    b = Bien(reference=nouvelle_reference(db), proprietaire_user_id=r.proprietaire_id, cree_par=r.proprietaire_id,
             residence_id=r.id, titre=r.titre, description=r.description,
             type_bien=r.type_logement if r.type_logement in TYPES_BIEN else "autre",
             categorie="residentiel", mode="location_saisonniere",
             statut="disponible" if r.disponible and not r.archived_at else "indisponible",
             prix_nuit=r.prix_par_nuit, devise=r.devise or "XOF", surface_batie_m2=r.superficie,
             nb_chambres=r.nb_chambres, nb_salles_eau=r.nb_salles_bain, equipements=r.equipements,
             adresse=r.adresse, ville=r.ville, commune=r.commune, quartier=r.quartier,
             latitude=r.latitude, longitude=r.longitude)
    db.add(b)
    db.flush()
    for i, url in enumerate([r.photo_facade_url, *(r.photos_supplementaires or [])]):
        if url:
            db.add(MediaBien(bien_id=b.id, type="photo", url=url, titre="Façade" if i == 0 else None, ordre=i))
    db.commit()
    return b
