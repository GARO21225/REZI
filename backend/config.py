"""
REZI — configuration centralisée.

Toutes les valeurs viennent des variables d'environnement (fichier `.env` en local,
`.env` du serveur en production — jamais dans le dépôt). Aucun secret n'a de valeur
par défaut : un secret absent désactive la fonction concernée au lieu d'en utiliser
un faux.

En production (`ENV=production`), `verifier_configuration()` refuse de démarrer
l'application si un réglage rendrait le service dangereux (clé de signature des
sessions vide ou connue, paiement simulé…).
"""
import os

from dotenv import load_dotenv

load_dotenv()


def _bool(nom: str, defaut: bool) -> bool:
    val = os.getenv(nom)
    if val is None or val.strip() == "":
        return defaut
    return val.strip().lower() in ("1", "true", "yes", "oui", "on")


def _liste(nom: str, defaut: str) -> list:
    return [x.strip() for x in os.getenv(nom, defaut).split(",") if x.strip()]


# Ancienne valeur par défaut écrite dans le code (publique) : ne doit jamais signer de jeton.
CLES_INTERDITES = {"", "rezi-super-secret-key-changez-en-prod", "changez-moi"}


class Settings:
    def __init__(self):
        self.ENV = os.getenv("ENV", "development").strip().lower()

        self.DATABASE_URL = os.getenv(
            "DATABASE_URL", "postgresql://postgres:password@localhost:5432/rezi"
        )

        # ── Sessions (JWT) ──
        self.SECRET_KEY = os.getenv("SECRET_KEY", "")
        self.JWT_ALGORITHM = "HS256"
        self.ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", str(60 * 24 * 7)))

        # ── Inscription / mots de passe ──
        # Inscription sans code de vérification : réservée au développement.
        self.ALLOW_REGISTER_WITHOUT_OTP = _bool("ALLOW_REGISTER_WITHOUT_OTP", not self.is_production)
        self.CODE_VERIFICATION_MINUTES = int(os.getenv("CODE_VERIFICATION_MINUTES", "10"))
        self.CODE_VERIFICATION_ESSAIS_MAX = int(os.getenv("CODE_VERIFICATION_ESSAIS_MAX", "5"))

        # ── Connexion avec Google / Apple (identifiants PUBLICS, aucun secret) ──
        # Google : « ID client OAuth » (type Application Web, + Android / iOS pour l'application mobile),
        # séparés par des virgules ; le premier est celui du site. Apple : « Services ID » (site) et
        # identifiant de l'application iOS. Vides = boutons masqués.
        self.GOOGLE_CLIENT_IDS = [x.strip() for x in os.getenv("GOOGLE_CLIENT_IDS", "").split(",") if x.strip()]
        self.APPLE_CLIENT_IDS = [x.strip() for x in os.getenv("APPLE_CLIENT_IDS", "").split(",") if x.strip()]

        # ── Email (Resend) ──
        self.RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
        # Expéditeur sur un domaine VÉRIFIÉ dans Resend (sinon Resend refuse l'envoi).
        self.RESEND_FROM = os.getenv("RESEND_FROM", "")
        # ── Email par SMTP (sans nom de domaine : Gmail avec mot de passe d'application, Brevo…) ──
        # Utilisé quand Resend n'est pas configuré. Port 587 (STARTTLS) : Hetzner bloque 25 et 465 en sortie.
        self.SMTP_HOST = os.getenv("SMTP_HOST", "")
        self.SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
        self.SMTP_USER = os.getenv("SMTP_USER", "")
        self.SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
        self.SMTP_FROM = os.getenv("SMTP_FROM", "")          # ex. REZI <mon.adresse@gmail.com> ; défaut : SMTP_USER
        self.SMTP_SSL = _bool("SMTP_SSL", False)              # True : TLS direct (port 465) au lieu de STARTTLS
        # Adresse publique de l'application (liens des emails, retours de paiement).
        self.APP_URL = os.getenv("APP_URL", "").rstrip("/")

        # ── Fichiers ──
        # URL publique sous laquelle /uploads est servi. Vide = URL relative (/uploads/...).
        self.PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
        self.UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")
        self.UPLOAD_MAX_MO = int(os.getenv("UPLOAD_MAX_MO", "10"))

        # ── Journaux ──
        self.LOG_JSON = _bool("LOG_JSON", self.is_production)

        # ── Proxy ──
        # True quand le backend n'est joignable QUE par nginx (cas du docker-compose) :
        # l'adresse IP du client est alors lue dans l'en-tête X-Real-IP posé par nginx.
        self.TRUST_PROXY_HEADERS = _bool("TRUST_PROXY_HEADERS", False)

        # ── CORS ──
        # Le jeton circule dans l'en-tête Authorization (pas de cookie) : les requêtes
        # « avec identifiants » ne sont jamais autorisées depuis une autre origine.
        self.CORS_ORIGINS = _liste("CORS_ORIGINS", "*")

        # ── Documentation de l'API ──
        self.DOCS_ENABLED = _bool("DOCS_ENABLED", not self.is_production)

        # ── Paiements ──
        # disabled   : aucun paiement en ligne (défaut en production tant que rien n'est configuré)
        # simulation : faux paiements, interdit en production
        # live       : appels réels aux opérateurs configurés
        self.PAYMENT_MODE = os.getenv(
            "PAYMENT_MODE", "disabled" if self.is_production else "simulation"
        ).strip().lower()
        self.CALLBACK_BASE_URL = os.getenv("CALLBACK_BASE_URL", "").rstrip("/")
        self.PAIEMENT_DEVISE = os.getenv("PAIEMENT_DEVISE", "XOF")

        self.ORANGE_MONEY_URL = os.getenv("ORANGE_MONEY_URL", "https://api.orange.com/orange-money-webpay/ci/v1")
        self.ORANGE_TOKEN_URL = os.getenv("ORANGE_TOKEN_URL", "https://api.orange.com/oauth/v3/token")
        # En-tête « Authorization: Basic … » fourni par le portail développeur Orange.
        self.ORANGE_AUTHORIZATION_HEADER = os.getenv("ORANGE_AUTHORIZATION_HEADER", "")
        self.ORANGE_MERCHANT_KEY = os.getenv("ORANGE_MERCHANT_KEY", "")
        # Devise Orange Money : « OUV » en bac à sable, « XOF » en production.
        self.ORANGE_DEVISE = os.getenv("ORANGE_DEVISE", "XOF")

        self.MTN_MOMO_URL = os.getenv("MTN_MOMO_URL", "https://sandbox.momodeveloper.mtn.com")
        self.MTN_MOMO_SUBSCRIPTION_KEY = os.getenv("MTN_MOMO_SUBSCRIPTION_KEY", "")
        self.MTN_MOMO_USER_ID = os.getenv("MTN_MOMO_USER_ID", "")
        self.MTN_MOMO_API_KEY = os.getenv("MTN_MOMO_API_KEY", "")
        self.MTN_ENV = os.getenv("MTN_ENV", "sandbox")

        self.WAVE_URL = os.getenv("WAVE_URL", "https://api.wave.com/v1")
        self.WAVE_API_KEY = os.getenv("WAVE_API_KEY", "")
        # Secret de signature des webhooks (tableau de bord Wave Business).
        self.WAVE_WEBHOOK_SECRET = os.getenv("WAVE_WEBHOOK_SECRET", "")

        # ── Agrégateurs (une seule intégration pour Orange, MTN, Moov, Wave et cartes) ──
        # CinetPay (https://cinetpay.com) : clés de l'espace marchand → Intégrations.
        self.CINETPAY_URL = os.getenv("CINETPAY_URL", "https://api-checkout.cinetpay.com/v2")
        self.CINETPAY_API_KEY = os.getenv("CINETPAY_API_KEY", "")
        self.CINETPAY_SITE_ID = os.getenv("CINETPAY_SITE_ID", "")
        self.CINETPAY_SECRET_KEY = os.getenv("CINETPAY_SECRET_KEY", "")   # facultatif : vérifie l'en-tête x-token
        self.CINETPAY_CANAUX = os.getenv("CINETPAY_CANAUX", "ALL")         # ALL | MOBILE_MONEY | CREDIT_CARD | WALLET
        self.CINETPAY_FRAIS_CLIENT = float(os.getenv("CINETPAY_FRAIS_CLIENT", "0"))   # ex. 0.03 = 3 % ajoutés au client
        # PayDunya (https://paydunya.com) : clés de l'application → Intégrer notre API.
        self.PAYDUNYA_MODE = os.getenv("PAYDUNYA_MODE", "test")             # test (bac à sable) | live
        self.PAYDUNYA_MASTER_KEY = os.getenv("PAYDUNYA_MASTER_KEY", "")
        self.PAYDUNYA_PRIVATE_KEY = os.getenv("PAYDUNYA_PRIVATE_KEY", "")
        self.PAYDUNYA_TOKEN = os.getenv("PAYDUNYA_TOKEN", "")
        self.PAYDUNYA_FRAIS_CLIENT = float(os.getenv("PAYDUNYA_FRAIS_CLIENT", "0"))

        # ── Tâches périodiques (rappels de loyers impayés, relances CRM) ──
        self.PLANIFICATEUR_ACTIF = os.getenv("PLANIFICATEUR_ACTIF", "false" if self.ENV == "test" else "true").lower() == "true"
        # Import automatique des infrastructures OpenStreetMap (1re fois, puis chaque mois)
        self.INFRA_IMPORT_AUTO = os.getenv("INFRA_IMPORT_AUTO", "false" if self.ENV == "test" else "true").lower() == "true"
        self.PLANIFICATEUR_INTERVALLE = max(60, int(os.getenv("PLANIFICATEUR_INTERVALLE", "900")))
        # File de messages Valkey pour Celery (ex. redis://valkey:6379/0). Si elle est définie, les
        # tâches périodiques tournent dans le conteneur « taches » et plus dans l'API.
        self.CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "").strip()
        # Moniteur « Push » d'Uptime Kuma (http://supervision:3001/api/push/<clé>) : appelé après chaque passage
        self.SUPERVISION_PUSH_URL = os.getenv("SUPERVISION_PUSH_URL", "").strip()

        # ── Visioconférence (Jitsi Meet ; serveur auto-hébergé possible) ──
        self.JITSI_URL = os.getenv("JITSI_URL", "https://meet.jit.si")

        # ── Firebase ──
        self.FIREBASE_CREDENTIALS_PATH = os.getenv("FIREBASE_CREDENTIALS_PATH", "serviceAccountKey.json")

    @property
    def is_production(self) -> bool:
        return getattr(self, "ENV", "development") == "production"

    def operateurs_configures(self) -> dict:
        """Opérateurs dont la configuration minimale est présente (mode live)."""
        return {
            "orange_money": bool(self.ORANGE_AUTHORIZATION_HEADER and self.ORANGE_MERCHANT_KEY and self.CALLBACK_BASE_URL and self.APP_URL),
            "mtn_momo": bool(self.MTN_MOMO_SUBSCRIPTION_KEY and self.MTN_MOMO_USER_ID and self.MTN_MOMO_API_KEY),
            "wave": bool(self.WAVE_API_KEY and self.WAVE_WEBHOOK_SECRET and self.CALLBACK_BASE_URL and self.APP_URL),
            "moov_money": False,  # aucune intégration Moov n'existe
            "cinetpay": bool(self.CINETPAY_API_KEY and self.CINETPAY_SITE_ID and self.CALLBACK_BASE_URL and self.APP_URL),
            "paydunya": bool(self.PAYDUNYA_MASTER_KEY and self.PAYDUNYA_PRIVATE_KEY and self.PAYDUNYA_TOKEN
                             and self.CALLBACK_BASE_URL and self.APP_URL),
        }


class ConfigurationInvalide(RuntimeError):
    pass


def verifier_configuration(s: "Settings") -> list:
    """Erreurs bloquantes ; vide si la configuration est acceptable."""
    erreurs = []
    if s.PAYMENT_MODE not in ("disabled", "simulation", "live"):
        erreurs.append(f"PAYMENT_MODE inconnu : {s.PAYMENT_MODE!r} (disabled | simulation | live)")
    if s.is_production:
        if s.SECRET_KEY in CLES_INTERDITES:
            erreurs.append("SECRET_KEY absente, vide ou connue publiquement : définissez une valeur aléatoire (openssl rand -hex 32).")
        if s.PAYMENT_MODE == "simulation":
            erreurs.append("PAYMENT_MODE=simulation est interdit en production.")
    return erreurs


settings = Settings()


def cle_de_signature() -> str:
    """Clé des JWT. En développement sans clé, une clé aléatoire par processus
    (les sessions ne survivent pas à un redémarrage, ce qui est sans gravité en local)."""
    if settings.SECRET_KEY not in CLES_INTERDITES:
        return settings.SECRET_KEY
    if settings.is_production:
        raise ConfigurationInvalide("SECRET_KEY invalide en production")
    global _cle_dev
    try:
        return _cle_dev
    except NameError:
        import secrets
        _cle_dev = secrets.token_hex(32)
        return _cle_dev
