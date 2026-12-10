"""Conversion de devises vers le franc CFA (XOF), à partir des taux saisis par un admin."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from models.devise import TauxChange, DEVISES


def taux_vers_xof(db: Session, devise: str, jour: Optional[date] = None) -> Optional[Decimal]:
    devise = (devise or "XOF").upper()
    if devise == "XOF":
        return Decimal(1)
    t = db.query(TauxChange).filter(TauxChange.devise == devise, TauxChange.date_effet <= (jour or date.today()))\
        .order_by(TauxChange.date_effet.desc(), TauxChange.id.desc()).first()
    return Decimal(t.taux_xof) if t else None


def en_xof(db: Session, montant, devise: str):
    """(montant en XOF arrondi au franc, taux appliqué). Lève 400 sans taux connu."""
    taux = taux_vers_xof(db, devise)
    if taux is None:
        raise HTTPException(400, f"Aucun taux de change {devise}→XOF n'est défini : contactez l'administration")
    return (Decimal(montant) * taux).quantize(Decimal(1), rounding=ROUND_HALF_UP), taux


def verifier_devise(devise: str) -> str:
    d = (devise or "XOF").upper()
    if d not in DEVISES:
        raise HTTPException(400, f"Devise non prise en charge : {d} (XOF, EUR, USD)")
    return d
