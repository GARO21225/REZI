"""Paramètres modifiables par un administrateur (Administration → ⚙️ Paramètres), comme dans rzi-camp.

- Prioritaires sur le fichier .env du serveur ; une case vide = la valeur de .env (ou rien) s'applique.
- Les valeurs SECRÈTES (mots de passe, clés d'API) sont chiffrées en base (Fernet, clé dérivée de SECRET_KEY)
  et ne sont JAMAIS renvoyées à l'écran : seulement « définie » et ses 4 derniers caractères.
- Chaque processus (API, tâches de fond) relit la table au plus toutes les 30 s : pas de redémarrage.
- Seuls les réglages de ce catalogue sont modifiables ; l'infrastructure (base, SECRET_KEY…) reste dans .env.
"""
import base64
import hashlib
import logging
import threading
import time

from cryptography.fernet import Fernet, InvalidToken

from config import settings

logger = logging.getLogger("rezi.parametres")

# (clé, libellé, groupe, type, secret, aide) — type : texte | entier | decimal | booleen | choix:a|b|c
CATALOGUE = [
    ("APP_URL", "Adresse publique du site", "Général", "texte", False, "Ex. https://204.168.229.74:8081 (liens des e-mails, retours de paiement)"),
    ("CALLBACK_BASE_URL", "Adresse publique de l'API (notifications de paiement)", "Général", "texte", False, "En général la même que l'adresse du site"),
    ("SMTP_HOST", "Serveur SMTP", "E-mails (codes d'inscription)", "texte", False, "Gmail : smtp.gmail.com — Brevo : smtp-relay.brevo.com"),
    ("SMTP_PORT", "Port SMTP", "E-mails (codes d'inscription)", "entier", False, "587 (Hetzner bloque 25 et 465)"),
    ("SMTP_USER", "Identifiant SMTP", "E-mails (codes d'inscription)", "texte", False, "Gmail : votre adresse complète"),
    ("SMTP_PASSWORD", "Mot de passe SMTP", "E-mails (codes d'inscription)", "texte", True, "Gmail : mot de passe d'application (16 lettres), pas le mot de passe du compte"),
    ("SMTP_FROM", "Expéditeur", "E-mails (codes d'inscription)", "texte", False, "Ex. REZI <rezi.ci@gmail.com>"),
    ("RESEND_API_KEY", "Clé Resend (si domaine vérifié)", "E-mails (codes d'inscription)", "texte", True, "Prioritaire sur SMTP quand l'expéditeur Resend est aussi rempli"),
    ("RESEND_FROM", "Expéditeur Resend", "E-mails (codes d'inscription)", "texte", False, "Adresse sur un domaine vérifié dans Resend"),
    ("PAYMENT_MODE", "Paiement en ligne", "Paiement", "choix:disabled|simulation|live", False, "disabled : fermé ; live : vrais paiements (simulation interdite en production)"),
    ("CINETPAY_API_KEY", "CinetPay — clé API", "Paiement — CinetPay", "texte", True, "Espace marchand CinetPay → Intégrations"),
    ("CINETPAY_SITE_ID", "CinetPay — Site ID", "Paiement — CinetPay", "texte", False, ""),
    ("CINETPAY_SECRET_KEY", "CinetPay — clé secrète (facultatif)", "Paiement — CinetPay", "texte", True, "Vérifie la signature x-token des notifications"),
    ("CINETPAY_CANAUX", "CinetPay — moyens proposés", "Paiement — CinetPay", "choix:ALL|MOBILE_MONEY|CREDIT_CARD|WALLET", False, ""),
    ("CINETPAY_FRAIS_CLIENT", "CinetPay — frais ajoutés au client", "Paiement — CinetPay", "decimal", False, "Ex. 0.03 = 3 % ; 0 = REZI absorbe la commission"),
    ("PAYDUNYA_MODE", "PayDunya — mode", "Paiement — PayDunya", "choix:test|live", False, "test = bac à sable, aucun argent réel"),
    ("PAYDUNYA_MASTER_KEY", "PayDunya — clé principale", "Paiement — PayDunya", "texte", True, ""),
    ("PAYDUNYA_PRIVATE_KEY", "PayDunya — clé privée", "Paiement — PayDunya", "texte", True, ""),
    ("PAYDUNYA_TOKEN", "PayDunya — token", "Paiement — PayDunya", "texte", True, ""),
    ("PAYDUNYA_FRAIS_CLIENT", "PayDunya — frais ajoutés au client", "Paiement — PayDunya", "decimal", False, ""),
    ("ORANGE_AUTHORIZATION_HEADER", "Orange Money — en-tête « Basic … »", "Paiement — opérateurs directs", "texte", True, "Portail développeur Orange"),
    ("ORANGE_MERCHANT_KEY", "Orange Money — clé marchand", "Paiement — opérateurs directs", "texte", True, ""),
    ("ORANGE_DEVISE", "Orange Money — devise", "Paiement — opérateurs directs", "choix:XOF|OUV", False, "OUV en bac à sable"),
    ("MTN_MOMO_URL", "MTN MoMo — adresse de l'API", "Paiement — opérateurs directs", "texte", False, "Bac à sable : https://sandbox.momodeveloper.mtn.com"),
    ("MTN_MOMO_SUBSCRIPTION_KEY", "MTN MoMo — clé d'abonnement", "Paiement — opérateurs directs", "texte", True, ""),
    ("MTN_MOMO_USER_ID", "MTN MoMo — identifiant utilisateur", "Paiement — opérateurs directs", "texte", False, ""),
    ("MTN_MOMO_API_KEY", "MTN MoMo — clé API", "Paiement — opérateurs directs", "texte", True, ""),
    ("MTN_ENV", "MTN MoMo — environnement", "Paiement — opérateurs directs", "texte", False, "sandbox, ou le nom fourni par MTN"),
    ("WAVE_API_KEY", "Wave — clé API", "Paiement — opérateurs directs", "texte", True, ""),
    ("WAVE_WEBHOOK_SECRET", "Wave — secret des notifications", "Paiement — opérateurs directs", "texte", True, ""),
    ("GOOGLE_CLIENT_IDS", "Google — identifiants client OAuth", "Connexion Google / Apple", "liste", False, "Séparés par des virgules (web, Android…)"),
    ("APPLE_CLIENT_IDS", "Apple — identifiants (Services ID / bundle)", "Connexion Google / Apple", "liste", False, "Séparés par des virgules"),
]
PAR_CLE = {c[0]: c for c in CATALOGUE}
ORIGINAUX = {cle: getattr(settings, cle, "") for cle in PAR_CLE}   # valeurs de .env au démarrage
_INTERVALLE = 30
_dernier = 0.0
_verrou = threading.Lock()


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("rezi-parametres|" + settings.SECRET_KEY).encode()).digest()))


def chiffrer(v: str) -> str:
    return _fernet().encrypt(v.encode()).decode()


def dechiffrer(v: str) -> str:
    try:
        return _fernet().decrypt(v.encode()).decode()
    except (InvalidToken, ValueError):
        logger.error("Paramètre secret illisible (SECRET_KEY changée ?) : à ressaisir dans Administration → Paramètres")
        return ""


def convertir(cle: str, brut: str):
    """Texte saisi → valeur typée ; lève ValueError si la saisie est invalide."""
    type_ = PAR_CLE[cle][3]
    v = (brut or "").strip()
    if type_ == "entier":
        return int(v)
    if type_ == "decimal":
        f = float(v.replace(",", "."))
        if not 0 <= f < 1:
            raise ValueError("entre 0 et 0.99")
        return f
    if type_ == "liste":
        return [x.strip() for x in v.split(",") if x.strip()]
    if type_.startswith("choix:"):
        if v not in type_[6:].split("|"):
            raise ValueError("valeur non proposée")
        return v
    if cle in ("APP_URL", "CALLBACK_BASE_URL"):
        if not v.startswith(("https://", "http://")):
            raise ValueError("doit commencer par https://")
        return v.rstrip("/")
    return v


def lire_base(db) -> dict:
    from models.parametre import Parametre
    out = {}
    for p in db.query(Parametre).all():
        if p.cle in PAR_CLE and p.valeur:
            out[p.cle] = dechiffrer(p.valeur) if PAR_CLE[p.cle][4] else p.valeur
    return out


def appliquer(db) -> None:
    """Met à jour `settings` : valeur saisie dans l'administration, sinon celle de .env."""
    valeurs = lire_base(db)
    for cle in PAR_CLE:
        if valeurs.get(cle):
            try:
                setattr(settings, cle, convertir(cle, valeurs[cle]))
                continue
            except ValueError:
                logger.error("Paramètre %s invalide en base : valeur de .env utilisée", cle)
        setattr(settings, cle, ORIGINAUX[cle])


def rafraichir_si_besoin(force: bool = False) -> None:
    """Relit la table au plus toutes les 30 s (appelé à chaque requête et avant chaque tâche de fond)."""
    global _dernier
    if not force and time.monotonic() - _dernier < _INTERVALLE:
        return
    with _verrou:
        if not force and time.monotonic() - _dernier < _INTERVALLE:
            return
        _dernier = time.monotonic()
        from database import SessionLocal
        db = SessionLocal()
        try:
            appliquer(db)
        except Exception as e:   # table absente (migration pas encore passée), base indisponible…
            logger.warning("Paramètres non relus (%s) : valeurs de .env conservées", type(e).__name__)
            db.rollback()
        finally:
            db.close()
