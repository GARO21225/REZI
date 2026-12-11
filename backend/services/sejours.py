"""Règles des séjours, au niveau des plateformes de réservation grand public.

- devis : nuits × prix, réduction semaine (7 nuits et +) ou mois (28 nuits et +), frais de ménage ;
  calculé UNIQUEMENT ici et figé dans la réservation (le navigateur ne fait qu'afficher ce devis).
  Aucun « frais de service » ni TVA n'est ajouté : REZI ne les facture pas aujourd'hui.
- disponibilité : réservations actives + dates bloquées par l'hôte + calendriers importés (iCal).
- annulation : montant remboursable selon les conditions choisies par l'hôte (flexible, modérée, stricte) ;
  une annulation par l'hôte rembourse tout. Le remboursement effectif dépend du paiement (Mobile Money).
- iCal : export du calendrier (lien secret, à coller dans Airbnb / Booking) et import du leur.
"""
import hashlib
import hmac
import ipaddress
import logging
import re
import socket
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy.orm import Session

from config import settings

logger = logging.getLogger("rezi.sejours")

POLITIQUES = {
    "flexible": "Remboursement intégral jusqu'à 24 h avant l'arrivée ; ensuite, rien n'est remboursé.",
    "moderee": "Remboursement intégral jusqu'à 5 jours avant l'arrivée ; ensuite, 50 %.",
    "stricte": "50 % remboursés jusqu'à 7 jours avant l'arrivée ; ensuite, rien n'est remboursé.",
}
STATUTS_ACTIFS = ("en_attente", "confirmee")


def _jour(x) -> date:
    return x.date() if isinstance(x, datetime) else x


def _arrondi(x: Decimal) -> Decimal:
    return x.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def devis(res, debut, fin, nb_personnes: int = 1) -> dict:
    d1, d2 = _jour(debut), _jour(fin)
    nuits = (d2 - d1).days
    if nuits <= 0:
        raise HTTPException(400, "La date de départ doit suivre la date d'arrivée")
    minimum = res.sejour_min_nuits or 1
    if nuits < minimum:
        raise HTTPException(400, f"Séjour minimum : {minimum} nuit(s)")
    if res.capacite and nb_personnes > res.capacite:
        raise HTTPException(400, f"Capacité maximale : {res.capacite} personnes")
    prix = Decimal(res.prix_par_nuit or 0)
    sous_total = prix * nuits
    pct, libelle = 0, None
    if nuits >= 28 and (res.reduction_mois_pct or 0) > 0:
        pct, libelle = res.reduction_mois_pct, "Réduction au mois"
    elif nuits >= 7 and (res.reduction_semaine_pct or 0) > 0:
        pct, libelle = res.reduction_semaine_pct, "Réduction à la semaine"
    reduction = _arrondi(sous_total * pct / 100) if pct else Decimal(0)
    menage = Decimal(res.frais_menage or 0)
    total = sous_total - reduction + menage
    return {"nuits": nuits, "prix_par_nuit": float(prix), "sous_total": float(sous_total),
            "reduction_pct": pct, "reduction_libelle": libelle, "reduction": float(reduction),
            "frais_menage": float(menage), "total": float(total), "devise": res.devise or "XOF",
            "nb_personnes": nb_personnes}


def periodes_occupees(db: Session, residence_id: int, a_partir_de: date = None):
    """Liste de (debut, fin exclue, origine) : réservations actives et dates bloquées."""
    from models.reservation import Reservation, Indisponibilite
    a_partir_de = a_partir_de or date.today()
    out = []
    for r in db.query(Reservation).filter(Reservation.residence_id == residence_id, Reservation.statut.in_(STATUTS_ACTIFS),
                                          Reservation.date_fin >= datetime.combine(a_partir_de, datetime.min.time())).all():
        out.append((_jour(r.date_debut), _jour(r.date_fin), "reservation"))
    for i in db.query(Indisponibilite).filter(Indisponibilite.residence_id == residence_id,
                                             Indisponibilite.date_fin > a_partir_de).all():
        out.append((i.date_debut, i.date_fin, i.source))
    return sorted(out)


def libre(db: Session, residence_id: int, debut, fin, sauf_reservation: int = None) -> bool:
    from models.reservation import Reservation, Indisponibilite
    d1, d2 = _jour(debut), _jour(fin)
    q = db.query(Reservation).filter(Reservation.residence_id == residence_id, Reservation.statut.in_(STATUTS_ACTIFS),
                                     Reservation.date_debut < datetime.combine(d2, datetime.min.time()),
                                     Reservation.date_fin > datetime.combine(d1, datetime.min.time()))
    if sauf_reservation:
        q = q.filter(Reservation.id != sauf_reservation)
    if q.first():
        return False
    return not db.query(Indisponibilite).filter(Indisponibilite.residence_id == residence_id,
                                                Indisponibilite.date_debut < d2, Indisponibilite.date_fin > d1).first()


def ids_occupes(db: Session, debut, fin) -> set:
    """Résidences NON disponibles sur la période (pour la recherche par dates)."""
    from models.reservation import Reservation, Indisponibilite
    d1, d2 = _jour(debut), _jour(fin)
    a = {x for (x,) in db.query(Reservation.residence_id).filter(
        Reservation.statut.in_(STATUTS_ACTIFS), Reservation.date_debut < datetime.combine(d2, datetime.min.time()),
        Reservation.date_fin > datetime.combine(d1, datetime.min.time())).distinct()}
    b = {x for (x,) in db.query(Indisponibilite.residence_id).filter(
        Indisponibilite.date_debut < d2, Indisponibilite.date_fin > d1).distinct()}
    return a | b


def remboursable(r, res, par_hote: bool, maintenant: datetime = None) -> Decimal:
    total = Decimal(r.prix_total or 0)
    if par_hote:
        return total
    maintenant = maintenant or datetime.now()
    delai = r.date_debut - maintenant.replace(tzinfo=None)
    politique = (res.politique_annulation if res else None) or "moderee"
    if politique == "flexible":
        return total if delai >= timedelta(hours=24) else Decimal(0)
    if politique == "stricte":
        return _arrondi(total / 2) if delai >= timedelta(days=7) else Decimal(0)
    return total if delai >= timedelta(days=5) else _arrondi(total / 2)


# ══ iCal ══
def jeton_ical(residence_id: int) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"ical:{residence_id}".encode(), hashlib.sha256).hexdigest()[:32]


def export_ical(db: Session, res) -> str:
    def ech(t):
        return (t or "").replace("\\", "\\\\").replace(";", "\;").replace(",", "\\,").replace("\n", "\\n")
    maintenant = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//REZI//Calendrier//FR", "CALSCALE:GREGORIAN",
              f"X-WR-CALNAME:{ech(res.titre)}"]
    for i, (d1, d2, origine) in enumerate(periodes_occupees(db, res.id)):
        if origine == "ical":
            continue   # ne pas renvoyer à une plateforme ce qu'elle nous a envoyé
        lignes += ["BEGIN:VEVENT", f"UID:rezi-{res.id}-{d1:%Y%m%d}-{i}@rezi", f"DTSTAMP:{maintenant}",
                   f"DTSTART;VALUE=DATE:{d1:%Y%m%d}", f"DTEND;VALUE=DATE:{d2:%Y%m%d}",
                   "SUMMARY:" + ("Réservé (REZI)" if origine == "reservation" else "Indisponible"), "END:VEVENT"]
    lignes.append("END:VCALENDAR")
    return "\r\n".join(lignes) + "\r\n"


def lire_ical(texte: str):
    """[(uid, debut, fin exclue, résumé)] depuis un calendrier iCal (événements sur journées)."""
    texte = re.sub(r"\r?\n[ \t]", "", texte)          # lignes repliées
    out = []
    for bloc in texte.split("BEGIN:VEVENT")[1:]:
        bloc = bloc.split("END:VEVENT")[0]
        champs = {}
        for ligne in bloc.splitlines():
            if ":" in ligne:
                cle, val = ligne.split(":", 1)
                champs[cle.split(";")[0].upper()] = val.strip()
        try:
            d1 = datetime.strptime(champs["DTSTART"][:8], "%Y%m%d").date()
            d2 = datetime.strptime(champs.get("DTEND", champs["DTSTART"])[:8], "%Y%m%d").date()
        except (KeyError, ValueError):
            continue
        if d2 <= d1:
            d2 = d1 + timedelta(days=1)
        out.append((champs.get("UID", f"{d1}-{d2}")[:300], d1, d2, champs.get("SUMMARY", "")[:200]))
    return out


def verifier_url_ical(url: str) -> str:
    """Lien https vers un serveur public uniquement : le serveur REZI ne doit jamais pouvoir être
    utilisé pour atteindre ses propres services internes (base, cache…) via un faux « calendrier »."""
    u = urllib.parse.urlparse((url or "").strip())
    if u.scheme != "https" or not u.hostname:
        raise ValueError("le lien du calendrier doit commencer par https://")
    try:
        adresses = {a[4][0] for a in socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)}
    except socket.gaierror:
        raise ValueError("adresse du calendrier introuvable")
    for a in adresses:
        ip = ipaddress.ip_address(a.split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise ValueError("adresse du calendrier non autorisée")
    return url.strip()


class _Redirections(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        verifier_url_ical(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def synchroniser_ical(db: Session, res) -> int:
    """Remplace les dates importées de la résidence par celles du calendrier externe. Renvoie leur nombre."""
    from models.reservation import Indisponibilite
    url = res.ical_import_url
    if not url:
        return 0
    try:
        requete = urllib.request.Request(verifier_url_ical(url), headers={"User-Agent": "REZI-calendrier/1.0"})
        with urllib.request.build_opener(_Redirections).open(requete, timeout=15) as rep:
            texte = rep.read(2_000_000).decode("utf-8", "replace")
        if "BEGIN:VCALENDAR" not in texte:
            raise ValueError("ce lien ne renvoie pas un calendrier iCal")
        evenements = [e for e in lire_ical(texte) if e[2] > date.today()]
    except Exception as e:   # réseau, format : l'erreur est gardée pour l'hôte, rien n'est effacé
        res.ical_erreur = str(e)[:300]
        res.ical_synchro_le = datetime.now(timezone.utc)
        db.commit()
        logger.warning("iCal résidence %s : %s", res.id, e)
        return 0
    db.query(Indisponibilite).filter(Indisponibilite.residence_id == res.id, Indisponibilite.source == "ical")\
        .delete(synchronize_session=False)
    for uid, d1, d2, resume in evenements:
        db.add(Indisponibilite(residence_id=res.id, date_debut=d1, date_fin=d2, source="ical", uid_externe=uid,
                               motif=(resume or "Réservé sur une autre plateforme")[:200]))
    res.ical_erreur, res.ical_synchro_le = None, datetime.now(timezone.utc)
    db.commit()
    return len(evenements)


def synchroniser_tous(db: Session) -> int:
    """Tâche planifiée : calendriers externes synchronisés au plus une fois par heure."""
    from models.residence import Residence
    limite = datetime.now(timezone.utc) - timedelta(hours=1)
    a_faire = db.query(Residence).filter(Residence.ical_import_url.isnot(None), Residence.archived_at.is_(None),
                                         (Residence.ical_synchro_le.is_(None)) | (Residence.ical_synchro_le < limite)).limit(50).all()
    return sum(synchroniser_ical(db, r) for r in a_faire)
