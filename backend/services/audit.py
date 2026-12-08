"""Journal d'audit : enregistre les actions sensibles. Une erreur d'écriture du journal est
signalée dans les journaux du serveur mais n'annule jamais l'action déjà validée."""
import logging

from sqlalchemy.orm import Session

from models.audit import JournalAudit

logger = logging.getLogger("rezi.audit")

# Clés jamais recopiées dans le journal
_INTERDITES = {"password", "mot_de_passe", "hashed_password", "token", "code", "fcm_token", "secret"}


def _propre(details):
    if not isinstance(details, dict):
        return details
    return {k: ("***" if any(x in k.lower() for x in _INTERDITES) else v) for k, v in details.items()}


def journaliser(db: Session, acteur, action: str, objet_type: str = None, objet_id: int = None,
                details: dict = None, request=None):
    try:
        ip = None
        if request is not None:
            from services.limitation import ip_client
            ip = ip_client(request)
        db.add(JournalAudit(acteur_id=getattr(acteur, "id", acteur), action=action, objet_type=objet_type,
                            objet_id=objet_id, details=_propre(details or {}), ip=ip))
        db.commit()
    except Exception as e:  # pragma: no cover
        db.rollback()
        logger.error("Journal d'audit non écrit (%s) : %s", action, type(e).__name__)
