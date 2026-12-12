"""Connexion avec Google ou Apple, sans service intermédiaire (ni Firebase ni bibliothèque du fournisseur).

Le navigateur ou l'application obtient de Google / Apple un « jeton d'identité » (JWT signé par eux).
Le serveur vérifie ici sa signature avec les clés publiques du fournisseur, son émetteur, son
destinataire (NOS identifiants clients, réglés dans .env), son expiration et l'email vérifié.
Seuls des identifiants publics sont nécessaires : aucun secret n'est stocké.
"""
import jwt
from fastapi import HTTPException

from config import settings

FOURNISSEURS = {
    "google": {"jwks": "https://www.googleapis.com/oauth2/v3/certs",
               "emetteurs": ("accounts.google.com", "https://accounts.google.com")},
    "apple": {"jwks": "https://appleid.apple.com/auth/keys", "emetteurs": ("https://appleid.apple.com",)},
}
_clients_jwks = {}


def identifiants(fournisseur: str):
    return settings.GOOGLE_CLIENT_IDS if fournisseur == "google" else settings.APPLE_CLIENT_IDS


def _cle_publique(fournisseur: str, jeton: str):
    client = _clients_jwks.get(fournisseur)
    if client is None:
        client = _clients_jwks[fournisseur] = jwt.PyJWKClient(FOURNISSEURS[fournisseur]["jwks"], cache_keys=True, lifespan=3600)
    return client.get_signing_key_from_jwt(jeton).key


def verifier(fournisseur: str, jeton: str) -> dict:
    """Renvoie {email, prenom, nom} d'un jeton valide, sinon lève une erreur 4xx."""
    if fournisseur not in FOURNISSEURS:
        raise HTTPException(404, "Fournisseur inconnu")
    clients = identifiants(fournisseur)
    if not clients:
        raise HTTPException(503, f"La connexion avec {fournisseur.capitalize()} n'est pas activée sur ce serveur")
    try:
        donnees = jwt.decode(jeton, _cle_publique(fournisseur, jeton), algorithms=["RS256"], audience=clients,
                             issuer=FOURNISSEURS[fournisseur]["emetteurs"], options={"require": ["exp", "iat", "iss", "aud", "sub"]},
                             leeway=60)
    except jwt.PyJWKClientError:
        raise HTTPException(503, "Clés du fournisseur injoignables, réessayez")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Jeton de connexion invalide ou expiré")
    email = (donnees.get("email") or "").lower().strip()
    if not email:
        raise HTTPException(400, "Aucun email associé à ce compte")
    # Sans email vérifié par le fournisseur, rattacher le compte permettrait de prendre le contrôle
    # d'un compte REZI existant portant cet email.
    if str(donnees.get("email_verified")).lower() != "true":
        raise HTTPException(401, "Email non vérifié par le fournisseur")
    return {"email": email, "prenom": (donnees.get("given_name") or "").strip(),
            "nom": (donnees.get("family_name") or "").strip(), "sub": donnees["sub"]}
