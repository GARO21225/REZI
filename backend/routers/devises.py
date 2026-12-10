from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from models.devise import TauxChange, DEVISES
from routers.auth import get_admin_user
from services.audit import journaliser
from services.devises import taux_vers_xof

router = APIRouter()


@router.get("/")
def devises(db: Session = Depends(get_db)):
    """Devises acceptées et taux en vigueur vers le FCFA (null = taux non défini)."""
    return [{"devise": d, "taux_xof": taux_vers_xof(db, d)} for d in DEVISES]


class TauxCreate(BaseModel):
    devise: str
    taux_xof: Decimal = Field(..., gt=0, le=1_000_000)
    date_effet: Optional[date] = None
    source: Optional[str] = Field(None, max_length=200)


@router.post("/taux")
def ajouter_taux(data: TauxCreate, admin=Depends(get_admin_user), db: Session = Depends(get_db)):
    devise = data.devise.upper()
    if devise not in DEVISES or devise == "XOF":
        raise HTTPException(400, "Devise : EUR ou USD")
    t = TauxChange(devise=devise, taux_xof=data.taux_xof, date_effet=data.date_effet or date.today(),
                   source=data.source, cree_par=admin.id)
    db.add(t)
    db.commit()
    journaliser(db, admin, "devise.taux", "taux_change", t.id, {"devise": devise, "taux_xof": str(data.taux_xof)})
    return {"id": t.id, "devise": devise, "taux_xof": t.taux_xof, "date_effet": t.date_effet}
