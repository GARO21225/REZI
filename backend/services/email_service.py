# ══ SERVICE EMAIL — Resend (domaine vérifié) ou SMTP (Gmail, Brevo… sans domaine) ══
import asyncio
import logging
import secrets
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

import httpx

from config import settings

logger = logging.getLogger("rezi.email")

RESEND_FROM = settings.RESEND_FROM
APP_URL = settings.APP_URL


def generer_otp(n=6):
    """Code numérique tiré par un générateur cryptographique."""
    return "".join(secrets.choice("0123456789") for _ in range(n))


def generer_token_reset():
    return secrets.token_urlsafe(32)


def _masquer(email: str) -> str:
    nom, _, domaine = (email or "").partition("@")
    return (nom[:2] + "***@" + domaine) if domaine else "***"


def moyen_email() -> str:
    """« resend », « smtp » ou « aucun » : ce qui sera utilisé pour envoyer les e-mails."""
    if settings.RESEND_API_KEY and settings.RESEND_FROM:
        return "resend"
    if settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD:
        return "smtp"
    return "aucun"


def _envoyer_smtp(to: str, subject: str, html: str) -> None:
    nom, adresse = parseaddr(settings.SMTP_FROM or settings.SMTP_USER)
    msg = EmailMessage()
    msg["From"] = formataddr((nom or "REZI", adresse or settings.SMTP_USER))
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content("Ouvrez ce message dans une messagerie qui affiche le HTML.")
    msg.add_alternative(html, subtype="html")
    contexte = ssl.create_default_context()
    if settings.SMTP_SSL:
        with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15, context=contexte) as s:
            s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            s.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as s:
            s.starttls(context=contexte)
            s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            s.send_message(msg)


async def envoyer_email(to: str, subject: str, html: str) -> bool:
    """Envoie un email (Resend si configuré, sinon SMTP). Renvoie False (sans lever) si l'envoi est impossible.
    Aucune clé par défaut : sans configuration, aucun email ne part (et le journal dit pourquoi)."""
    moyen = moyen_email()
    if moyen == "aucun":
        logger.warning("Email non envoyé (%s) : ni Resend (RESEND_API_KEY + RESEND_FROM) ni SMTP "
                       "(SMTP_HOST + SMTP_USER + SMTP_PASSWORD) n'est configuré", _masquer(to))
        return False
    if moyen == "smtp":
        try:
            await asyncio.to_thread(_envoyer_smtp, to, subject, html)
            return True
        except smtplib.SMTPAuthenticationError:
            logger.error("SMTP : identifiant ou mot de passe refusé par %s (Gmail : mot de passe d'application)", settings.SMTP_HOST)
        except Exception as e:  # réseau, port bloqué, TLS…
            logger.error("Erreur d'envoi SMTP (%s) via %s:%s : %s", _masquer(to), settings.SMTP_HOST, settings.SMTP_PORT, type(e).__name__)
        return False
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={"from": settings.RESEND_FROM, "to": [to], "subject": subject, "html": html},
                timeout=10,
            )
        ok = resp.status_code in (200, 201)
        if not ok:
            logger.error("Resend a refusé l'email (%s) : HTTP %s", _masquer(to), resp.status_code)
        return ok
    except Exception as e:  # réseau, délai…
        logger.error("Erreur d'envoi d'email (%s) : %s", _masquer(to), type(e).__name__)
        return False


async def envoyer_otp(email: str, prenom: str, code: str) -> bool:
    from html import escape
    html = f"""
    <div style="font-family:'Helvetica Neue',Arial,sans-serif;max-width:520px;margin:0 auto;background:#0b0f1a;color:#fff;border-radius:16px;overflow:hidden">
      <div style="background:linear-gradient(135deg,#f5a623,#e8855a);padding:32px;text-align:center">
        <div style="font-size:36px;font-weight:900;letter-spacing:6px;font-family:Georgia,serif">REZI</div>
        <div style="font-size:13px;opacity:.85;margin-top:4px;letter-spacing:2px;text-transform:uppercase">Application de réservation — Côte d'Ivoire</div>
      </div>
      <div style="padding:32px">
        <h2 style="margin:0 0 12px;font-size:22px">Bonjour {escape(prenom)} 👋</h2>
        <p style="color:#8892a4;font-size:14px;line-height:1.6;margin-bottom:24px">
          Voici votre code de vérification pour activer votre compte REZI.
        </p>
        <div style="background:#1c2640;border:2px solid #f5a623;border-radius:14px;padding:24px;text-align:center;margin-bottom:24px">
          <div style="font-size:42px;font-weight:900;letter-spacing:12px;color:#f5a623;font-family:monospace">{code}</div>
          <div style="font-size:12px;color:#8892a4;margin-top:8px">⏱️ Valable {settings.CODE_VERIFICATION_MINUTES} minutes</div>
        </div>
        <p style="color:#8892a4;font-size:12px;line-height:1.6">
          Si vous n'avez pas créé de compte REZI, ignorez cet email.
        </p>
      </div>
      <div style="background:#131929;padding:16px;text-align:center;font-size:11px;color:#4a5568">
        REZI · Côte d'Ivoire
      </div>
    </div>
    """
    return await envoyer_email(email, "🔐 Votre code de vérification REZI", html)

async def envoyer_bienvenue(email: str, prenom: str) -> bool:
    from html import escape
    html = f"""
    <div style="font-family:'Helvetica Neue',Arial,sans-serif;max-width:520px;margin:0 auto;background:#0b0f1a;color:#fff;border-radius:16px;overflow:hidden">
      <div style="background:linear-gradient(135deg,#f5a623,#e8855a);padding:32px;text-align:center">
        <div style="font-size:36px;font-weight:900;letter-spacing:6px;font-family:Georgia,serif">REZI</div>
      </div>
      <div style="padding:32px">
        <h2 style="margin:0 0 12px;font-size:24px">Bienvenue sur REZI, {escape(prenom)} ! 🎉</h2>
        <p style="color:#8892a4;font-size:14px;line-height:1.6;margin-bottom:24px">
          Votre compte est activé. Vous pouvez maintenant réserver les meilleures résidences de Côte d'Ivoire.
        </p>
        <div style="display:flex;gap:12px;flex-direction:column;margin-bottom:24px">
          <div style="background:#1c2640;border-radius:10px;padding:14px;display:flex;align-items:center;gap:12px">
            <span style="font-size:24px">🗺️</span>
            <div><div style="font-weight:700;font-size:13px">Explorez la carte</div><div style="color:#8892a4;font-size:12px">Trouvez des résidences près de vous</div></div>
          </div>
          <div style="background:#1c2640;border-radius:10px;padding:14px;display:flex;align-items:center;gap:12px">
            <span style="font-size:24px">📅</span>
            <div><div style="font-weight:700;font-size:13px">Réservez en ligne</div><div style="color:#8892a4;font-size:12px">Paiement Mobile Money sécurisé</div></div>
          </div>
          <div style="background:#1c2640;border-radius:10px;padding:14px;display:flex;align-items:center;gap:12px">
            <span style="font-size:24px">🧭</span>
            <div><div style="font-weight:700;font-size:13px">Navigation GPS</div><div style="color:#8892a4;font-size:12px">Itinéraire vers votre résidence</div></div>
          </div>
        </div>
        <a href="{APP_URL or '#'}" style="display:block;background:linear-gradient(135deg,#f5a623,#e8855a);color:#fff;text-align:center;padding:14px;border-radius:10px;text-decoration:none;font-weight:700;font-size:15px">
          Accéder à REZI →
        </a>
      </div>
      <div style="background:#131929;padding:16px;text-align:center;font-size:11px;color:#4a5568">
        REZI · Côte d'Ivoire
      </div>
    </div>
    """
    return await envoyer_email(email, "🏠 Bienvenue sur REZI — Côte d'Ivoire", html)

async def envoyer_code_reinitialisation(email: str, prenom: str, code: str) -> bool:
    """Code de réinitialisation : le mot de passe ne change que lorsque l'utilisateur
    saisit ce code avec son nouveau mot de passe."""
    from html import escape
    html = f"""
    <div style="font-family:'Helvetica Neue',Arial,sans-serif;max-width:520px;margin:0 auto;background:#0b0f1a;color:#fff;border-radius:16px;overflow:hidden">
      <div style="background:linear-gradient(135deg,#f5a623,#e8855a);padding:32px;text-align:center">
        <div style="font-size:36px;font-weight:900;letter-spacing:6px;font-family:Georgia,serif">REZI</div>
      </div>
      <div style="padding:32px">
        <h2 style="margin:0 0 12px;font-size:22px">Bonjour {escape(prenom)} 🔑</h2>
        <p style="color:#8892a4;font-size:14px;line-height:1.6;margin-bottom:24px">
          Voici votre code pour choisir un nouveau mot de passe. Votre mot de passe actuel reste valable tant que ce code n'est pas utilisé.
        </p>
        <div style="background:#1c2640;border:2px solid #f5a623;border-radius:14px;padding:24px;text-align:center;margin-bottom:24px">
          <div style="font-size:42px;font-weight:900;letter-spacing:12px;color:#f5a623;font-family:monospace">{code}</div>
          <div style="font-size:12px;color:#8892a4;margin-top:8px">⏱️ Valable {settings.CODE_VERIFICATION_MINUTES} minutes</div>
        </div>
        <p style="color:#8892a4;font-size:12px;line-height:1.6;margin-top:20px">
          Si vous n'avez pas demandé cette réinitialisation, ignorez cet email : rien ne change.
        </p>
      </div>
      <div style="background:#131929;padding:16px;text-align:center;font-size:11px;color:#4a5568">
        REZI · Côte d'Ivoire
      </div>
    </div>
    """
    return await envoyer_email(email, "🔑 Votre code de réinitialisation REZI", html)
