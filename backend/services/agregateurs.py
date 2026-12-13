"""
Agrégateurs de paiement (Côte d'Ivoire) : CinetPay et PayDunya.

Une seule intégration par agrégateur donne accès à Orange Money, MTN MoMo, Moov Money, Wave et aux cartes
bancaires : la personne est envoyée sur la page de paiement sécurisée de l'agrégateur, y choisit son moyen,
puis revient sur REZI.

Règle de sécurité (identique aux opérateurs) : une notification reçue ne confirme JAMAIS un paiement par
son contenu. Elle déclenche seulement une vérification serveur-à-serveur auprès de l'agrégateur, avec nos
clés : c'est cette réponse (statut + montant) qui fait foi.

⚠️ ÉTAT (13/12/2026) : écrit d'après les SDK publiés (SDK Python officiel PayDunya 1.0.7 ; plusieurs SDK
CinetPay concordants : API v2 « api-checkout.cinetpay.com »), NON VÉRIFIÉ avec un compte marchand réel.
Faire un premier paiement réel de petit montant (bac à sable PayDunya, puis production) avant de l'annoncer.
"""
import hashlib
import hmac
import re

import httpx

from config import settings

TIMEOUT = httpx.Timeout(20.0)


def _texte_simple(t: str, n: int = 100) -> str:
    """Description sans caractères spéciaux (CinetPay les refuse dans « description »)."""
    return re.sub(r"[^0-9A-Za-zÀ-ÿ ]+", " ", t or "").strip()[:n] or "REZI"


def _retour(reference: str) -> str:
    """Page de retour : route du backend (accepte GET et POST), qui renvoie la personne sur le site."""
    return f"{settings.CALLBACK_BASE_URL}/api/paiements/retour/{reference}"


# ══════════════════ CINETPAY (API v2) ══════════════════
async def cinetpay_initier(numero: str, montant, reference: str, description: str, client: dict = None) -> dict:
    client = client or {}
    corps = {
        "apikey": settings.CINETPAY_API_KEY,
        "site_id": settings.CINETPAY_SITE_ID,
        "transaction_id": reference,
        "amount": int(montant),                     # FCFA entiers, multiple de 5 (voir montant_agregateur)
        "currency": "XOF",
        "description": _texte_simple(description),
        "notify_url": f"{settings.CALLBACK_BASE_URL}/api/paiements/webhook/cinetpay",
        "return_url": _retour(reference),
        "channels": settings.CINETPAY_CANAUX,
        "lang": "fr",
        "metadata": reference,
    }
    # Données réelles de la personne seulement (jamais d'adresse inventée) : la page CinetPay demande le reste.
    for cle, val in (("customer_name", client.get("nom")), ("customer_surname", client.get("prenom")),
                     ("customer_email", client.get("email")), ("customer_phone_number", numero)):
        if val:
            corps[cle] = str(val)
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        r = await c.post(f"{settings.CINETPAY_URL}/payment", json=corps)
    try:
        d = r.json()
    except ValueError:
        return {"succes": False, "message": "CinetPay : réponse illisible"}
    if str(d.get("code")) == "201" and (d.get("data") or {}).get("payment_url"):
        return {"succes": True, "reference_externe": f"CINETPAY-{reference}",
                "payment_url": d["data"]["payment_url"],
                "message": "Finalisez le paiement sur la page sécurisée CinetPay"}
    return {"succes": False, "message": f"CinetPay : {d.get('description') or d.get('message') or 'initialisation refusée'}"}


async def cinetpay_statut(reference: str) -> dict:
    """Statut réel (vérification serveur-à-serveur). ACCEPTED → confirmé ; REFUSED → échoué ; sinon en cours."""
    corps = {"apikey": settings.CINETPAY_API_KEY, "site_id": settings.CINETPAY_SITE_ID, "transaction_id": reference}
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        r = await c.post(f"{settings.CINETPAY_URL}/payment/check", json=corps)
    d = r.json()
    data = d.get("data") or {}
    statut = str(data.get("status") or "").upper()
    if statut == "ACCEPTED":
        return {"statut": "confirme", "montant": data.get("amount")}
    if statut == "REFUSED":
        return {"statut": "echoue"}
    return {"statut": "initie"}


# Champs concaténés, dans cet ordre, pour l'en-tête x-token (HMAC-SHA256 avec la clé secrète du compte).
CHAMPS_XTOKEN = ("cpm_site_id", "cpm_trans_id", "cpm_trans_date", "cpm_amount", "cpm_currency", "signature",
                 "payment_method", "cel_phone_num", "cpm_phone_prefixe", "cpm_language", "cpm_version",
                 "cpm_payment_config", "cpm_page_action", "cpm_custom", "cpm_designation", "cpm_error_message")


def cinetpay_xtoken_valide(donnees: dict, entete: str) -> bool:
    """Vérifie l'en-tête x-token si la clé secrète est configurée (sinon : pas de vérification par signature,
    la vérification serveur-à-serveur reste de toute façon obligatoire)."""
    if not settings.CINETPAY_SECRET_KEY:
        return True
    if not entete:
        return False
    chaine = "".join(str(donnees.get(k) or "") for k in CHAMPS_XTOKEN)
    attendu = hmac.new(settings.CINETPAY_SECRET_KEY.encode(), chaine.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendu, entete.strip())


# ══════════════════ PAYDUNYA (API HTTP/JSON v1) ══════════════════
def _paydunya_base() -> str:
    return "https://app.paydunya.com/" + ("api/v1/" if settings.PAYDUNYA_MODE == "live" else "sandbox-api/v1/")


def _paydunya_entetes() -> dict:
    return {"PAYDUNYA-MASTER-KEY": settings.PAYDUNYA_MASTER_KEY, "PAYDUNYA-PRIVATE-KEY": settings.PAYDUNYA_PRIVATE_KEY,
            "PAYDUNYA-TOKEN": settings.PAYDUNYA_TOKEN, "Content-Type": "application/json"}


async def paydunya_initier(numero: str, montant, reference: str, description: str, client: dict = None) -> dict:
    corps = {
        "invoice": {"total_amount": int(montant), "description": description[:200]},
        "store": {"name": "REZI"},
        "custom_data": {"reference": reference},
        "actions": {"callback_url": f"{settings.CALLBACK_BASE_URL}/api/paiements/webhook/paydunya",
                    "return_url": _retour(reference), "cancel_url": _retour(reference)},
    }
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        r = await c.post(_paydunya_base() + "checkout-invoice/create", json=corps, headers=_paydunya_entetes())
    try:
        d = r.json()
    except ValueError:
        return {"succes": False, "message": "PayDunya : réponse illisible"}
    if str(d.get("response_code")) == "00" and d.get("token"):
        return {"succes": True, "reference_externe": d["token"], "payment_url": d.get("response_text"),
                "message": "Finalisez le paiement sur la page sécurisée PayDunya"}
    return {"succes": False, "message": f"PayDunya : {d.get('response_text') or 'initialisation refusée'}"}


async def paydunya_statut(token: str) -> dict:
    """Statut réel de la facture : completed → confirmé ; cancelled / failed → échoué ; sinon en cours."""
    async with httpx.AsyncClient(timeout=TIMEOUT) as c:
        r = await c.get(_paydunya_base() + f"checkout-invoice/confirm/{token}", headers=_paydunya_entetes())
    d = r.json()
    if str(d.get("response_code")) != "00":
        return {"statut": "initie"}
    statut = str(d.get("status") or "").lower()
    montant = (d.get("invoice") or {}).get("total_amount")
    if statut == "completed":
        return {"statut": "confirme", "montant": montant}
    if statut in ("cancelled", "failed"):
        return {"statut": "echoue"}
    return {"statut": "initie"}


def paydunya_jeton(donnees: dict) -> str:
    """Jeton de facture dans une notification PayDunya (formulaire « data[invoice][token] » ou JSON)."""
    for cle in ("data[invoice][token]", "token"):
        if donnees.get(cle):
            return str(donnees[cle])
    data = donnees.get("data")
    if isinstance(data, dict):
        return str((data.get("invoice") or {}).get("token") or data.get("token") or "")
    return ""
