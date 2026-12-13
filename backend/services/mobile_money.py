"""
Intégrations Mobile Money (Côte d'Ivoire) : Orange Money, MTN MoMo, Wave, Moov Money,
et agrégateurs CinetPay / PayDunya (services/agregateurs.py).

Trois modes, choisis par PAYMENT_MODE (voir config.py) :
  - disabled   : aucun paiement en ligne (défaut en production tant que rien n'est configuré) ;
  - simulation : faux paiements, uniquement hors production, marqués `simule=True` ;
  - live       : appels réels, uniquement pour les opérateurs dont la configuration est complète.

⚠️ ÉTAT DES INTÉGRATIONS RÉELLES (07/12/2026) — aucune n'a été testée avec un compte marchand :
  - Orange Money WebPay : flux OAuth + webpayment + notification avec `notif_token`, écrit
    d'après la documentation publique, NON VÉRIFIÉ avec un compte réel.
  - MTN MoMo Collections : jeton via /collection/token/ puis requesttopay, NON VÉRIFIÉ.
  - Wave Checkout : sessions + webhook signé (Wave-Signature), NON VÉRIFIÉ.
  - Moov Money : aucune intégration (toujours refusé en mode live).
Ne pas annoncer le paiement en ligne comme opérationnel avant un essai réel par opérateur.
"""
import base64
import hashlib
import hmac
import time
import uuid
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

import httpx

from config import settings


class OperateurIndisponible(Exception):
    """Opérateur non configuré ou paiement en ligne désactivé."""


def generer_reference() -> str:
    return f"RZI-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:10].upper()}"


def operateur_disponible(operateur: str) -> bool:
    if settings.PAYMENT_MODE == "simulation":
        return True
    if settings.PAYMENT_MODE == "live":
        return settings.operateurs_configures().get(operateur, False)
    return False


def _simulation(operateur: str, reference: str) -> dict:
    return {
        "succes": True,
        "simule": True,
        "reference_externe": f"SIM-{operateur.upper()}-{uuid.uuid4().hex[:12].upper()}",
        "message": "Paiement SIMULÉ (aucun argent réel — environnement de développement)",
    }


# ══ ORANGE MONEY ══
async def _jeton_orange(client: httpx.AsyncClient) -> str:
    resp = await client.post(
        settings.ORANGE_TOKEN_URL,
        headers={"Authorization": settings.ORANGE_AUTHORIZATION_HEADER, "Accept": "application/json"},
        data={"grant_type": "client_credentials"},
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


async def initier_paiement_orange_money(numero: str, montant: float, reference: str, description: str) -> dict:
    async with httpx.AsyncClient() as client:
        jeton = await _jeton_orange(client)
        resp = await client.post(
            f"{settings.ORANGE_MONEY_URL}/webpayment",
            headers={"Authorization": f"Bearer {jeton}", "Content-Type": "application/json",
                     "Accept": "application/json"},
            json={
                "merchant_key": settings.ORANGE_MERCHANT_KEY,
                "currency": settings.ORANGE_DEVISE,
                "order_id": reference,
                "amount": int(montant),
                "return_url": f"{settings.APP_URL}/?paiement={reference}",
                "cancel_url": f"{settings.APP_URL}/?paiement={reference}&annule=1",
                "notif_url": f"{settings.CALLBACK_BASE_URL}/api/paiements/webhook/orange",
                "lang": "fr",
                "reference": "REZI",
            },
            timeout=30,
        )
    data = resp.json() if resp.content else {}
    if resp.status_code in (200, 201) and data.get("payment_url"):
        return {
            "succes": True,
            "reference_externe": data.get("pay_token"),
            "jeton_notification": data.get("notif_token"),
            "payment_url": data.get("payment_url"),
        }
    return {"succes": False, "message": data.get("message", "Erreur Orange Money")}


# ══ MTN MOMO ══
async def _jeton_mtn(client: httpx.AsyncClient) -> str:
    basic = base64.b64encode(f"{settings.MTN_MOMO_USER_ID}:{settings.MTN_MOMO_API_KEY}".encode()).decode()
    resp = await client.post(
        f"{settings.MTN_MOMO_URL}/collection/token/",
        headers={"Authorization": f"Basic {basic}", "Ocp-Apim-Subscription-Key": settings.MTN_MOMO_SUBSCRIPTION_KEY},
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def _devise_mtn() -> str:
    # Le bac à sable MTN n'accepte que l'EUR.
    return "EUR" if settings.MTN_ENV == "sandbox" else settings.PAIEMENT_DEVISE


async def initier_paiement_mtn_momo(numero: str, montant: float, reference: str, description: str) -> dict:
    transaction_id = str(uuid.uuid4())
    async with httpx.AsyncClient() as client:
        jeton = await _jeton_mtn(client)
        resp = await client.post(
            f"{settings.MTN_MOMO_URL}/collection/v1_0/requesttopay",
            headers={
                "Authorization": f"Bearer {jeton}",
                "X-Reference-Id": transaction_id,
                "X-Target-Environment": settings.MTN_ENV,
                "Ocp-Apim-Subscription-Key": settings.MTN_MOMO_SUBSCRIPTION_KEY,
                "Content-Type": "application/json",
            },
            json={
                "amount": str(int(montant)),
                "currency": _devise_mtn(),
                "externalId": reference,
                "payer": {"partyIdType": "MSISDN", "partyId": numero.replace("+", "").replace(" ", "")},
                "payerMessage": description[:160],
                "payeeNote": f"REZI {reference}",
            },
            timeout=30,
        )
    if resp.status_code == 202:
        return {"succes": True, "reference_externe": transaction_id}
    return {"succes": False, "message": "Erreur MTN MoMo"}


async def statut_mtn(reference_externe: str) -> dict:
    async with httpx.AsyncClient() as client:
        jeton = await _jeton_mtn(client)
        resp = await client.get(
            f"{settings.MTN_MOMO_URL}/collection/v1_0/requesttopay/{reference_externe}",
            headers={
                "Authorization": f"Bearer {jeton}",
                "X-Target-Environment": settings.MTN_ENV,
                "Ocp-Apim-Subscription-Key": settings.MTN_MOMO_SUBSCRIPTION_KEY,
            },
            timeout=15,
        )
    data = resp.json() if resp.status_code == 200 else {}
    statut = {"SUCCESSFUL": "confirme", "FAILED": "echoue"}.get(data.get("status"), "initie")
    return {"statut": statut, "montant": data.get("amount"), "devise": data.get("currency")}


# ══ WAVE ══
async def initier_paiement_wave(numero: str, montant: float, reference: str, description: str) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{settings.WAVE_URL}/checkout/sessions",
            headers={"Authorization": f"Bearer {settings.WAVE_API_KEY}", "Content-Type": "application/json"},
            json={
                "amount": str(int(montant)),
                "currency": settings.PAIEMENT_DEVISE,
                "client_reference": reference,
                "success_url": f"{settings.APP_URL}/?paiement={reference}",
                "error_url": f"{settings.APP_URL}/?paiement={reference}&erreur=1",
            },
            timeout=30,
        )
    data = resp.json() if resp.content else {}
    if resp.status_code in (200, 201):
        return {"succes": True, "reference_externe": data.get("id"), "wave_launch_url": data.get("wave_launch_url")}
    return {"succes": False, "message": data.get("message", "Erreur Wave")}


async def statut_wave(reference_externe: str) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{settings.WAVE_URL}/checkout/sessions/{reference_externe}",
            headers={"Authorization": f"Bearer {settings.WAVE_API_KEY}"},
            timeout=15,
        )
    data = resp.json() if resp.status_code == 200 else {}
    statut = {"succeeded": "confirme", "cancelled": "echoue"}.get(data.get("payment_status"), "initie")
    if data.get("checkout_status") == "expired" and statut != "confirme":
        statut = "echoue"
    return {"statut": statut, "montant": data.get("amount"), "devise": data.get("currency")}


def signature_wave_valide(corps_brut: bytes, entete: str, tolerance_s: int = 300) -> bool:
    """En-tête `Wave-Signature: t=<horodatage>,v1=<hmac>` ; HMAC-SHA256 de `<t><corps>`."""
    if not settings.WAVE_WEBHOOK_SECRET or not entete:
        return False
    elements = [p.strip().split("=", 1) for p in entete.split(",") if "=" in p]
    t = next((v for k, v in elements if k == "t"), None)
    signatures = [v for k, v in elements if k == "v1"]
    if not t or not signatures or not t.isdigit() or abs(time.time() - int(t)) > tolerance_s:
        return False
    attendu = hmac.new(settings.WAVE_WEBHOOK_SECRET.encode(), t.encode() + corps_brut, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(attendu, s) for s in signatures)


# ══ MOOV ══
async def initier_paiement_moov(numero: str, montant: float, reference: str, description: str) -> dict:
    return {"succes": False, "message": "Moov Money n'est pas encore disponible"}


from services import agregateurs  # noqa: E402

AGREGATEURS = ("cinetpay", "paydunya")

INITIATEURS = {
    "cinetpay": agregateurs.cinetpay_initier,
    "paydunya": agregateurs.paydunya_initier,
    "orange_money": initier_paiement_orange_money,
    "mtn_momo": initier_paiement_mtn_momo,
    "wave": initier_paiement_wave,
    "moov_money": initier_paiement_moov,
}


async def initier(operateur: str, numero: str, montant: float, reference: str, description: str, client: dict = None) -> dict:
    if not operateur_disponible(operateur):
        raise OperateurIndisponible(operateur)
    if settings.PAYMENT_MODE == "simulation":
        return _simulation(operateur, reference)
    try:
        if operateur in AGREGATEURS:
            return await INITIATEURS[operateur](numero=numero, montant=montant, reference=reference,
                                                description=description, client=client)
        return await INITIATEURS[operateur](numero=numero, montant=montant, reference=reference, description=description)
    except httpx.HTTPError:
        return {"succes": False, "message": "Opérateur injoignable, réessayez dans un instant"}


async def verifier_statut_paiement(operateur: str, reference_externe: str, simule: bool = False) -> dict:
    """Statut auprès de l'opérateur. Un paiement simulé n'est jamais confirmé
    en dehors du mode simulation."""
    if simule:
        if settings.PAYMENT_MODE == "simulation":
            return {"statut": "confirme", "simule": True}
        return {"statut": "initie"}
    if settings.PAYMENT_MODE != "live" or not operateur_disponible(operateur):
        return {"statut": "initie"}
    try:
        if operateur == "mtn_momo":
            return await statut_mtn(reference_externe)
        if operateur == "wave":
            return await statut_wave(reference_externe)
        if operateur == "cinetpay":   # référence externe « CINETPAY-<notre référence> »
            return await agregateurs.cinetpay_statut(reference_externe.removeprefix("CINETPAY-"))
        if operateur == "paydunya":
            return await agregateurs.paydunya_statut(reference_externe)
    except (httpx.HTTPError, ValueError):
        pass
    # Orange : la confirmation arrive par notification (webhook) uniquement.
    return {"statut": "initie"}


# Frais affichés au client selon l'opérateur
FRAIS_OPERATEURS = {
    "orange_money": 0.02,
    "mtn_momo": 0.015,
    "wave": 0.01,
    "moov_money": 0.02,
}


def taux_frais(operateur: str) -> float:
    """Agrégateurs : frais ajoutés au client fixés par REZI (Paramètres ou .env ; 0 = REZI absorbe la commission)."""
    if operateur == "cinetpay":
        return settings.CINETPAY_FRAIS_CLIENT
    if operateur == "paydunya":
        return settings.PAYDUNYA_FRAIS_CLIENT
    return FRAIS_OPERATEURS.get(operateur, 0.02)


def calculer_frais(montant, operateur: str) -> Decimal:
    """Frais en FCFA entiers (calcul exact, arrondi au franc le plus proche)."""
    taux = Decimal(str(taux_frais(operateur)))
    frais = (Decimal(montant) * taux).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    if operateur == "cinetpay":
        # CinetPay exige un montant multiple de 5 : les frais complètent au multiple de 5 supérieur.
        reste = (Decimal(montant) + frais) % 5
        if reste:
            frais += 5 - reste
    return frais
