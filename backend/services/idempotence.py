"""
Création idempotente : un même envoi ne crée jamais deux fois le même objet.

Le client envoie l'en-tête « Idempotency-Key » (une clé unique par formulaire). Si une
création portant cette clé a déjà réussi pour cet utilisateur et cette route, la route
renvoie l'objet déjà créé au lieu d'en créer un second (double clic, Entrée + clic,
réseau lent qui fait renvoyer le formulaire). Sans en-tête : comportement inchangé.
"""
from typing import Optional

from fastapi import Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models.idempotence import CleIdempotence

ENTETE = "idempotency-key"


def cle(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    v = (request.headers.get(ENTETE) or "").strip()
    return v[:100] if 8 <= len(v) else None


def deja_cree(db: Session, request: Optional[Request], user_id: Optional[int], route: str) -> Optional[int]:
    """Identifiant de l'objet déjà créé avec cette clé, sinon None."""
    k = cle(request)
    if not k:
        return None
    row = db.query(CleIdempotence).filter(CleIdempotence.cle == k, CleIdempotence.user_id == user_id,
                                          CleIdempotence.route == route).first()
    return row.objet_id if row else None


def memoriser(db: Session, request: Optional[Request], user_id: Optional[int], route: str, objet_id: int) -> bool:
    """À appeler dans la même transaction que la création, AVANT le commit.
    Faux si un envoi simultané a déjà pris la clé (la contrainte unique tranche) : l'appelant annule alors."""
    k = cle(request)
    if not k:
        return True
    try:
        with db.begin_nested():
            db.add(CleIdempotence(cle=k, user_id=user_id, route=route, objet_id=objet_id))
            db.flush()
        return True
    except IntegrityError:
        return False
