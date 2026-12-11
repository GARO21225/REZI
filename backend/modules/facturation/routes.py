"""
Factures d'honoraires : brouillon → émise (numéro définitif, plus modifiable) → payée, ou annulée (motif).
Aucune suppression d'une facture émise. Calculs en Decimal, arrondis à l'unité pour le franc CFA.
"""
import html
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from modules.commun import Montant
from modules.facturation.models import Facture
from modules.location.models import MODES_PAIEMENT
from modules.organisations.acces import GESTION, exiger
from modules.organisations.models import Organisation
from routers.auth import get_current_active_user
from services import idempotence
from services.audit import journaliser

router = APIRouter()


class Ligne(BaseModel):
    libelle: str = Field(..., min_length=2, max_length=300)
    quantite: Montant = Field(Decimal(1), gt=0, le=Decimal("1e6"))
    prix_unitaire: Montant = Field(..., ge=0, le=Decimal("1e12"))


class FactureIn(BaseModel):
    organisation_id: int
    client_id: Optional[int] = None
    client_nom: str = Field(..., min_length=2, max_length=200)
    client_adresse: Optional[str] = Field(None, max_length=1000)
    objet: str = Field(..., min_length=3, max_length=300)
    lignes: List[Ligne] = Field(..., min_length=1, max_length=50)
    tva_pct: Montant = Field(Decimal(18), ge=0, le=100)      # TVA Côte d'Ivoire : 18 % (0 si exonéré)
    devise: str = "XOF"
    transaction_id: Optional[int] = None
    bail_id: Optional[int] = None
    delai_paiement_jours: int = Field(30, ge=0, le=365)
    notes: Optional[str] = Field(None, max_length=3000)

    @field_validator("devise")
    @classmethod
    def _d(cls, v):
        if v not in ("XOF", "EUR", "USD"):
            raise ValueError("devise : XOF, EUR, USD")
        return v


def _arrondi(v: Decimal, devise: str) -> Decimal:
    return v.quantize(Decimal("1") if devise == "XOF" else Decimal("0.01"), rounding=ROUND_HALF_UP)


def _calculer(data: FactureIn):
    ht = sum((Decimal(l.quantite) * Decimal(l.prix_unitaire) for l in data.lignes), Decimal(0))
    ht = _arrondi(ht, data.devise)
    tva = _arrondi(ht * Decimal(data.tva_pct) / 100, data.devise)
    return ht, tva, ht + tva


def _num(v):
    return None if v is None else (int(v) if Decimal(v) == Decimal(v).to_integral() else float(v))


def _sortie(f: Facture) -> dict:
    return {"id": f.id, "organisation_id": f.organisation_id, "numero": f.numero, "client_id": f.client_id,
            "client_nom": f.client_nom, "client_adresse": f.client_adresse, "objet": f.objet, "lignes": f.lignes,
            "montant_ht": _num(f.montant_ht), "tva_pct": _num(f.tva_pct), "montant_tva": _num(f.montant_tva),
            "montant_ttc": _num(f.montant_ttc), "devise": f.devise, "transaction_id": f.transaction_id, "bail_id": f.bail_id,
            "statut": f.statut, "date_emission": f.date_emission.isoformat() if f.date_emission else None,
            "date_echeance": f.date_echeance.isoformat() if f.date_echeance else None,
            "payee_le": f.payee_le.isoformat() if f.payee_le else None, "mode_paiement": f.mode_paiement,
            "motif_annulation": f.motif_annulation, "notes": f.notes,
            "en_retard": f.statut == "emise" and bool(f.date_echeance) and f.date_echeance < date.today()}


def _facture(db: Session, user, facture_id: int, roles=GESTION) -> Facture:
    f = db.query(Facture).filter(Facture.id == facture_id).first()
    if not f:
        raise HTTPException(404, "Facture introuvable")
    exiger(db, user, f.organisation_id, roles=roles)
    return f


@router.post("/")
def creer(data: FactureIn, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Crée un brouillon (modifiable) ; le numéro n'est attribué qu'à l'émission."""
    exiger(db, user, data.organisation_id)
    existant = idempotence.deja_cree(db, request, user.id, "facture")
    if existant:
        f = db.query(Facture).filter(Facture.id == existant).first()
        if f:
            return _sortie(f)
    ht, tva, ttc = _calculer(data)
    f = Facture(organisation_id=data.organisation_id, client_id=data.client_id, client_nom=data.client_nom,
                client_adresse=data.client_adresse, objet=data.objet,
                lignes=[{"libelle": l.libelle, "quantite": _num(l.quantite), "prix_unitaire": _num(l.prix_unitaire)} for l in data.lignes],
                montant_ht=ht, tva_pct=data.tva_pct, montant_tva=tva, montant_ttc=ttc, devise=data.devise,
                transaction_id=data.transaction_id, bail_id=data.bail_id, notes=data.notes, statut="brouillon",
                date_echeance=date.today() + timedelta(days=data.delai_paiement_jours), cree_par=user.id)
    db.add(f)
    db.flush()
    idempotence.memoriser(db, request, user.id, "facture", f.id)
    db.commit()
    db.refresh(f)
    return _sortie(f)


@router.get("/")
def lister(organisation_id: int, statut: Optional[str] = None, user: User = Depends(get_current_active_user),
           db: Session = Depends(get_db)):
    exiger(db, user, organisation_id, roles=GESTION + ("lecteur",))
    q = db.query(Facture).filter(Facture.organisation_id == organisation_id)
    if statut:
        q = q.filter(Facture.statut == statut)
    factures = [_sortie(f) for f in q.order_by(Facture.id.desc()).limit(1000).all()]
    a_encaisser = sum((Decimal(str(f["montant_ttc"])) for f in factures if f["statut"] == "emise"), Decimal(0))
    annee = date.today().year
    encaisse_annee = sum((Decimal(str(f["montant_ttc"])) for f in factures
                          if f["statut"] == "payee" and f["payee_le"] and f["payee_le"].startswith(str(annee))), Decimal(0))
    return {"factures": factures, "a_encaisser": _num(a_encaisser), "encaisse_annee": _num(encaisse_annee),
            "en_retard": sum(1 for f in factures if f["en_retard"])}


@router.put("/{facture_id}")
def modifier(facture_id: int, data: FactureIn, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    f = _facture(db, user, facture_id)
    if f.statut != "brouillon":
        raise HTTPException(400, "Une facture émise ne se modifie plus : annulez-la et faites-en une nouvelle")
    ht, tva, ttc = _calculer(data)
    f.client_id, f.client_nom, f.client_adresse, f.objet = data.client_id, data.client_nom, data.client_adresse, data.objet
    f.lignes = [{"libelle": l.libelle, "quantite": _num(l.quantite), "prix_unitaire": _num(l.prix_unitaire)} for l in data.lignes]
    f.montant_ht, f.tva_pct, f.montant_tva, f.montant_ttc, f.devise, f.notes = ht, data.tva_pct, tva, ttc, data.devise, data.notes
    f.date_echeance = date.today() + timedelta(days=data.delai_paiement_jours)
    db.commit()
    return _sortie(f)


@router.post("/{facture_id}/emettre")
def emettre(facture_id: int, request: Request, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    f = _facture(db, user, facture_id)
    if f.statut != "brouillon":
        raise HTTPException(400, f"Facture déjà {f.statut}")
    n = db.execute(text("SELECT nextval('factures_numero_seq')")).scalar()
    f.numero, f.statut, f.date_emission = f"FA-{date.today():%Y}-{n:06d}", "emise", date.today()
    db.commit()
    journaliser(db, user, "facture.emise", "facture", f.id, {"numero": f.numero, "ttc": str(f.montant_ttc)}, request)
    return _sortie(f)


class PaiementIn(BaseModel):
    payee_le: date
    mode: str

    @field_validator("mode")
    @classmethod
    def _m(cls, v):
        if v not in MODES_PAIEMENT:
            raise ValueError(f"mode : {', '.join(MODES_PAIEMENT)}")
        return v


@router.post("/{facture_id}/payee")
def marquer_payee(facture_id: int, data: PaiementIn, request: Request, user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    f = _facture(db, user, facture_id)
    if f.statut != "emise":
        raise HTTPException(400, "Seule une facture émise peut être réglée")
    if data.payee_le > date.today():
        raise HTTPException(400, "Date de paiement dans le futur")
    f.statut, f.payee_le, f.mode_paiement = "payee", data.payee_le, data.mode
    db.commit()
    journaliser(db, user, "facture.payee", "facture", f.id, {"numero": f.numero}, request)
    return _sortie(f)


class AnnulationIn(BaseModel):
    motif: str = Field(..., min_length=3, max_length=300)


@router.post("/{facture_id}/annuler")
def annuler(facture_id: int, data: AnnulationIn, request: Request, user: User = Depends(get_current_active_user),
            db: Session = Depends(get_db)):
    f = _facture(db, user, facture_id, roles=("responsable", "administrateur"))
    if f.statut in ("annulee", "payee"):
        raise HTTPException(400, f"Facture déjà {f.statut}")
    f.statut, f.motif_annulation = "annulee", data.motif
    db.commit()
    journaliser(db, user, "facture.annulee", "facture", f.id, {"numero": f.numero, "motif": data.motif}, request)
    return _sortie(f)


@router.get("/{facture_id}/document", response_class=HTMLResponse)
def document(facture_id: int, user: User = Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Facture imprimable (PDF par « Imprimer → Enregistrer en PDF »)."""
    f = _facture(db, user, facture_id, roles=GESTION + ("lecteur",))
    org = db.query(Organisation).filter(Organisation.id == f.organisation_id).first()
    h = lambda v: html.escape(str(v if v is not None else ""))   # noqa: E731
    dev = "FCFA" if f.devise == "XOF" else f.devise
    m = lambda v: f"{Decimal(v):,.0f}".replace(",", " ") + f" {dev}" if f.devise == "XOF" else f"{Decimal(v):,.2f} {dev}".replace(",", " ")   # noqa: E731
    titre = f"Facture {f.numero}" if f.numero else "Facture (brouillon)"
    d_emission = f.date_emission.strftime("%d/%m/%Y") if f.date_emission else "—"
    d_echeance = f.date_echeance.strftime("%d/%m/%Y") if f.date_echeance else "—"
    lignes = "".join(f"<tr><td>{h(l['libelle'])}</td><td class='n'>{h(l['quantite'])}</td><td class='n'>{m(l['prix_unitaire'])}</td>"
                     f"<td class='n'>{m(Decimal(str(l['quantite'])) * Decimal(str(l['prix_unitaire'])))}</td></tr>" for l in f.lignes)
    etat = {"brouillon": "BROUILLON — sans valeur", "annulee": f"ANNULÉE — {h(f.motif_annulation)}",
            "payee": f"Réglée le {f.payee_le:%d/%m/%Y}" if f.payee_le else "Réglée", "emise": ""}[f.statut]
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>{h(titre)}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:780px;margin:30px auto;color:#111;padding:0 20px}}
h1{{font-size:22px;margin:0}}.n{{text-align:right}}table{{width:100%;border-collapse:collapse;margin:20px 0}}
th,td{{padding:8px;border-bottom:1px solid #ddd;font-size:14px}}th{{text-align:left;background:#f5f5f5}}
.tot td{{border:none}}.etat{{color:#b91c1c;font-weight:700;margin:10px 0}}.entete{{display:flex;justify-content:space-between;gap:20px}}
@media print{{button{{display:none}}}}</style></head><body>
<button onclick="print()">Imprimer / enregistrer en PDF</button>
<div class="entete"><div><h1>{h(org.nom if org else '')}</h1><div>{h(getattr(org, 'adresse', '') or '')} {h(getattr(org, 'ville', '') or '')}</div></div>
<div style="text-align:right"><h1>{h(titre)}</h1><div>Date : {d_emission}</div><div>Échéance : {d_echeance}</div></div></div>
<p><b>Facturé à :</b> {h(f.client_nom)}<br/>{h(f.client_adresse or '')}</p>
<p><b>Objet :</b> {h(f.objet)}</p>{f'<p class="etat">{etat}</p>' if etat else ''}
<table><tr><th>Désignation</th><th class="n">Qté</th><th class="n">Prix unitaire</th><th class="n">Montant</th></tr>{lignes}</table>
<table class="tot"><tr><td class="n">Total HT</td><td class="n" style="width:180px">{m(f.montant_ht)}</td></tr>
<tr><td class="n">TVA {h(_num(f.tva_pct))} %</td><td class="n">{m(f.montant_tva)}</td></tr>
<tr><td class="n"><b>Total TTC</b></td><td class="n"><b>{m(f.montant_ttc)}</b></td></tr></table>
{f'<p style="font-size:13px">{h(f.notes)}</p>' if f.notes else ''}
</body></html>"""
