"""
Tâches périodiques (pas de crontab à poser sur le serveur). En production, elles tournent dans
le conteneur « taches » (Celery + Valkey, voir taches.py) ; sans CELERY_BROKER_URL
(développement, tests), l'API les exécute elle-même dans une boucle interne.

Toutes les PLANIFICATEUR_INTERVALLE secondes (défaut 15 min) :
  - loyers : une échéance impayée après sa date limite déclenche UN rappel au locataire (s'il a
    un compte) et UNE alerte au gestionnaire du bail ;
  - CRM : une relance arrivée à échéance et non faite déclenche UN rappel à l'agent concerné.
Chaque rappel est daté en base : jamais deux fois le même, même après un redémarrage.
Un verrou PostgreSQL (pg_try_advisory_lock) garantit qu'un seul processus exécute le passage
si l'API tourne un jour avec plusieurs processus. Une tâche en échec est journalisée, sans
arrêter les autres ni la boucle.
"""
import asyncio
import logging
from datetime import date, datetime, timedelta, timezone

import anyio.to_thread
from sqlalchemy import text
from sqlalchemy.orm import Session

from config import settings
from database import SessionLocal, engine

logger = logging.getLogger("rezi.planificateur")
VERROU = 7_202_612   # identifiant arbitraire du verrou consultatif PostgreSQL
_tache = None


def rappels_loyers(db: Session, aujourd_hui: date = None) -> int:
    from modules.location import echeancier as ech
    from modules.location.models import Bail, Echeance
    from services.notifications import notifier

    aujourd_hui = aujourd_hui or date.today()
    for b in db.query(Bail).filter(Bail.statut == "actif").all():
        ech.generer(db, b, aujourd_hui)
    db.commit()
    retards = db.query(Echeance).filter(Echeance.date_limite < aujourd_hui, Echeance.retard_signale_le.is_(None),
                                        Echeance.quittance_numero.is_(None)).all()
    n = 0
    for e in retards:
        if ech.reste(e) <= 0:
            continue
        b = db.query(Bail).filter(Bail.id == e.bail_id).first()
        e.retard_signale_le = datetime.now(timezone.utc)
        db.commit()   # daté AVANT l'envoi : un plantage ne produit pas de doublon au passage suivant
        montant = ech.reste(e)
        texte = f"{b.reference} — {e.periode:%m/%Y} : reste {int(montant) if montant == int(montant) else montant} {b.devise}"
        if b.locataire_user_id:
            notifier(db, b.locataire_user_id, "location", "Loyer en retard", texte, action="location",
                     donnees={"bail_id": b.id, "echeance_id": e.id})
        for uid in _gestionnaires(db, b):
            if uid != b.locataire_user_id:
                notifier(db, uid, "location", "Impayé de loyer", f"{b.locataire_nom} · {texte}", action="location",
                         donnees={"bail_id": b.id, "echeance_id": e.id})
        n += 1
    return n


def _gestionnaires(db: Session, bail) -> set:
    from modules.organisations.models import MembreOrganisation
    ids = {x for x in (bail.bailleur_user_id, bail.cree_par) if x}
    if bail.organisation_id:
        ids |= {m.user_id for m in db.query(MembreOrganisation).filter(
            MembreOrganisation.organisation_id == bail.organisation_id, MembreOrganisation.actif.is_(True),
            MembreOrganisation.role.in_(("responsable", "administrateur"))).all()}
    return ids


def rappels_relances(db: Session, maintenant: datetime = None) -> int:
    from modules.crm.models import Relance, Client
    from services.notifications import notifier

    maintenant = maintenant or datetime.now(timezone.utc)
    dues = db.query(Relance).filter(Relance.faite.is_(False), Relance.echeance <= maintenant,
                                    Relance.rappel_envoye_le.is_(None), Relance.agent_id.isnot(None)).all()
    for r in dues:
        r.rappel_envoye_le = maintenant
        db.commit()
        c = db.query(Client).filter(Client.id == r.client_id).first() if r.client_id else None
        qui = (" — " + (" ".join(x for x in (c.prenom, c.nom) if x) or c.raison_sociale or "")) if c else ""
        notifier(db, r.agent_id, "rendez_vous", "Relance à faire", f"{r.titre}{qui}", action="crm",
                 donnees={"relance_id": r.id, "organisation_id": r.organisation_id})
    return len(dues)


def calendriers_externes(db: Session) -> int:
    from services.sejours import synchroniser_tous
    return synchroniser_tous(db)


TACHES = (("loyers en retard", rappels_loyers), ("relances CRM", rappels_relances),
          ("calendriers iCal", calendriers_externes))


def executer_une_fois() -> dict:
    """Un passage complet ; renvoie le nombre de rappels par tâche ({} : passage déjà en cours ailleurs).

    Le verrou consultatif PostgreSQL appartient à UNE connexion : il est pris et rendu sur une
    connexion dédiée, gardée pendant tout le passage. (Pris par la session de travail, il restait
    détenu à vie : après un commit, la session change de connexion et le déverrouillage partait
    sur une autre — plus aucun rappel ne partait ensuite.)
    """
    resultats = {}
    with engine.connect() as verrou:
        if not verrou.execute(text("SELECT pg_try_advisory_lock(:v)"), {"v": VERROU}).scalar():
            return {}
        try:
            db = SessionLocal()
            try:
                for nom, tache in TACHES:
                    try:
                        resultats[nom] = tache(db)
                    except Exception:
                        db.rollback()
                        logger.exception("Planificateur : échec de la tâche « %s »", nom)
                        resultats[nom] = None
            finally:
                db.close()
        finally:
            verrou.execute(text("SELECT pg_advisory_unlock(:v)"), {"v": VERROU})
            verrou.commit()
    if any(resultats.values()):
        logger.info("Planificateur : %s", resultats)
    return resultats


VERROU_OSM = 724_133_002


def _noter_etat(marque: str, etat: dict):
    """Résultat du dernier import, lu par /api/sig/infrastructures/etat (diagnostic depuis le site ou curl)."""
    import json
    try:
        with open(marque + ".etat.json", "w") as f:
            json.dump(etat, f, ensure_ascii=False)
    except OSError:
        pass


def infrastructures_si_besoin(maintenant: datetime = None) -> dict:
    """Écoles, santé, marchés… de la Côte d'Ivoire (OpenStreetMap) : importés AUTOMATIQUEMENT la première fois,
    puis mis à jour une fois par mois (rien n'est jamais supprimé ni ajouté deux fois). Avant, il fallait lancer
    `importer_infrastructures.py` à la main sur le serveur : la carte restait vide si personne ne le faisait.
    Un échec (Overpass indisponible) est réessayé au bout de 6 heures."""
    import os
    from modules.sig import osm
    from modules.sig.models import PointInteret
    if not settings.INFRA_IMPORT_AUTO:
        return {"statut": "désactivé"}
    maintenant = maintenant or datetime.now(timezone.utc)
    marque = os.path.join(settings.UPLOAD_DIR, ".infrastructures_osm")
    try:
        derniere = datetime.fromisoformat(open(marque).read().strip())
    except (OSError, ValueError):
        derniere = None
    with engine.connect() as verrou:
        if not verrou.execute(text("SELECT pg_try_advisory_lock(:v)"), {"v": VERROU_OSM}).scalar():
            return {"statut": "déjà en cours"}
        try:
            db = SessionLocal()
            try:
                vide = not db.query(PointInteret.id).filter(PointInteret.source == osm.SOURCE_OSM).first()
                delai = timedelta(hours=6) if vide else timedelta(days=30)
                if derniere and maintenant - derniere < delai:
                    return {"statut": "à jour"}
                with open(marque, "w") as f:          # noté AVANT : un échec n'est pas retenté à chaque passage
                    f.write(maintenant.isoformat())
                logger.warning("Infrastructures : téléchargement OpenStreetMap…")
                try:
                    r = osm.importer(db, osm.telecharger())
                except Exception as e:
                    _noter_etat(marque, {"statut": "échec", "le": maintenant.isoformat(), "erreur": str(e)[:500]})
                    raise
                _noter_etat(marque, {"statut": "importé", "le": maintenant.isoformat(), **r})
                logger.warning("Infrastructures : %s", r)
                return {"statut": "importé", **r}
            finally:
                db.close()
        except Exception:
            logger.exception("Infrastructures : import OpenStreetMap impossible (nouvel essai dans 6 h)")
            return {"statut": "échec"}
        finally:
            verrou.execute(text("SELECT pg_advisory_unlock(:v)"), {"v": VERROU_OSM})
            verrou.commit()


async def _boucle():
    await asyncio.sleep(30)   # laisse l'API démarrer
    while True:
        try:
            await anyio.to_thread.run_sync(executer_une_fois)
            await anyio.to_thread.run_sync(infrastructures_si_besoin)
        except Exception:
            logger.exception("Planificateur : passage interrompu")
        await asyncio.sleep(settings.PLANIFICATEUR_INTERVALLE)


def demarrer():
    global _tache
    if settings.CELERY_BROKER_URL:
        logger.info("Tâches périodiques confiées à Celery (conteneur « taches »)")
        return
    if settings.PLANIFICATEUR_ACTIF and _tache is None:
        _tache = asyncio.get_running_loop().create_task(_boucle())
        logger.info("Planificateur démarré (toutes les %s s)", settings.PLANIFICATEUR_INTERVALLE)


async def arreter():
    global _tache
    if _tache:
        _tache.cancel()
        _tache = None
