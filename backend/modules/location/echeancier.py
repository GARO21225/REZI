"""
Calcul de l'échéancier d'un bail et répartition des encaissements.

- Une échéance par mois civil, du mois de début du bail jusqu'au mois en cours (jamais
  d'échéance future : on ne réclame pas un loyer pas encore exigible) et au plus jusqu'à
  la date de fin du bail.
- Premier et dernier mois au prorata des jours occupés (arrondi à l'unité en XOF).
- Génération idempotente : une échéance par (bail, mois), contrainte unique en base.
"""
import calendar
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import text
from sqlalchemy.orm import Session

from modules.location.models import Bail, Echeance

DEVISES_SANS_DECIMALES = ("XOF", "XAF")


def arrondi(montant: Decimal, devise: str) -> Decimal:
    pas = Decimal("1") if devise in DEVISES_SANS_DECIMALES else Decimal("0.01")
    return Decimal(montant).quantize(pas, rounding=ROUND_HALF_UP)


def _mois_suivant(d: date) -> date:
    return date(d.year + (d.month == 12), 1 if d.month == 12 else d.month + 1, 1)


def periodes(bail: Bail, jusqu_a: date):
    """(premier jour du mois, début couvert, fin couverte) pour chaque mois dû."""
    mois = date(bail.date_debut.year, bail.date_debut.month, 1)
    limite = min(jusqu_a, bail.date_fin) if bail.date_fin else jusqu_a
    while mois <= limite:
        dernier = date(mois.year, mois.month, calendar.monthrange(mois.year, mois.month)[1])
        debut = max(mois, bail.date_debut)
        fin = min(dernier, bail.date_fin) if bail.date_fin else dernier
        if debut <= fin:
            yield mois, debut, fin
        mois = _mois_suivant(mois)


def montants(bail: Bail, mois: date, debut: date, fin: date):
    jours_mois = calendar.monthrange(mois.year, mois.month)[1]
    jours = (fin - debut).days + 1
    ratio = Decimal(jours) / Decimal(jours_mois)
    loyer = arrondi(Decimal(bail.loyer_mensuel) * ratio, bail.devise)
    charges = arrondi(Decimal(bail.charges_mensuelles or 0) * ratio, bail.devise)
    return loyer, charges


def date_limite(bail: Bail, mois: date, debut: date) -> date:
    jour = min(bail.jour_echeance, calendar.monthrange(mois.year, mois.month)[1])
    return max(date(mois.year, mois.month, jour), debut)


def generer(db: Session, bail: Bail, aujourd_hui: date = None) -> int:
    """Crée les échéances manquantes ; renvoie leur nombre. Ne modifie jamais une échéance existante."""
    if bail.statut != "actif" and not bail.date_fin:
        return 0
    aujourd_hui = aujourd_hui or date.today()
    existantes = {p for (p,) in db.query(Echeance.periode).filter(Echeance.bail_id == bail.id).all()}
    n = 0
    for mois, debut, fin in periodes(bail, aujourd_hui):
        if mois in existantes:
            continue
        loyer, charges = montants(bail, mois, debut, fin)
        db.add(Echeance(bail_id=bail.id, periode=mois, debut=debut, fin=fin, date_limite=date_limite(bail, mois, debut),
                        loyer=loyer, charges=charges, montant_paye=Decimal(0)))
        n += 1
    if n:
        db.flush()
    return n


def du(e: Echeance) -> Decimal:
    return Decimal(e.loyer) + Decimal(e.charges)


def reste(e: Echeance) -> Decimal:
    return du(e) - Decimal(e.montant_paye)


def statut(e: Echeance, aujourd_hui: date = None) -> str:
    aujourd_hui = aujourd_hui or date.today()
    if reste(e) <= 0:
        return "payee"
    if e.date_limite < aujourd_hui:
        return "en_retard"
    return "partielle" if Decimal(e.montant_paye) > 0 else "a_payer"


def attribuer_quittance(db: Session, e: Echeance):
    """Numéro de quittance attribué une seule fois, quand l'échéance est intégralement payée."""
    if e.quittance_numero or reste(e) > 0:
        return
    n = db.execute(text("SELECT nextval('quittances_numero_seq')")).scalar()
    e.quittance_numero = f"QT-{date.today():%Y}-{n:06d}"
    e.quittance_le = datetime.now(timezone.utc)
