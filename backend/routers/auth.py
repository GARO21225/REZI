import hashlib
import hmac
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt as _bcrypt
from fastapi import APIRouter, Depends, HTTPException, Form, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
import jwt
from jwt import InvalidTokenError as JWTError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from config import settings, cle_de_signature
from database import get_db
from models.user import User
from models.verification import CodeVerification
from services.limitation import limiter, noter, oublier
from services.audit import journaliser

logger = logging.getLogger("rezi.auth")

router = APIRouter()

ALGORITHM = settings.JWT_ALGORITHM
ACCESS_TOKEN_EXPIRE_MINUTES = settings.ACCESS_TOKEN_EXPIRE_MINUTES
MOT_DE_PASSE_MIN = 6

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

UPLOAD_DIR = settings.UPLOAD_DIR
os.makedirs(f"{UPLOAD_DIR}/documents", exist_ok=True)
os.makedirs(f"{UPLOAD_DIR}/photos", exist_ok=True)

OBJET_INSCRIPTION = "inscription"
OBJET_REINITIALISATION = "reinitialisation"


def hash_password(p: str) -> str:
    return _bcrypt.hashpw(p[:72].encode(), _bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _bcrypt.checkpw(plain[:72].encode(), hashed.encode())
    except Exception:
        return False


# ── Fichiers téléversés ──
# Signatures (« nombres magiques ») des formats acceptés : l'extension seule ne suffit pas.
_SIGNATURES = {
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "webp": [b"RIFF"],
    "pdf": [b"%PDF-"],
}


def save_file(upload, folder):
    ext = (upload.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in _SIGNATURES:
        raise HTTPException(400, f"Format non autorisé : {ext}")
    max_octets = settings.UPLOAD_MAX_MO * 1024 * 1024
    contenu = upload.file.read(max_octets + 1)
    if len(contenu) > max_octets:
        raise HTTPException(413, f"Fichier trop volumineux (maximum {settings.UPLOAD_MAX_MO} Mo)")
    if not any(contenu.startswith(sig) for sig in _SIGNATURES[ext]) or (ext == "webp" and contenu[8:12] != b"WEBP"):
        raise HTTPException(400, "Le contenu du fichier ne correspond pas à son format")
    filename = f"{uuid.uuid4()}.{ext}"
    path = f"{UPLOAD_DIR}/{folder}/{filename}"
    with open(path, "wb") as f:
        f.write(contenu)
    chemin_public = f"uploads/{folder}/{filename}"
    return f"{settings.PUBLIC_BASE_URL}/{chemin_public}" if settings.PUBLIC_BASE_URL else f"/{chemin_public}"


def create_token(data):
    payload = data.copy()
    payload["exp"] = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(payload, cle_de_signature(), algorithm=ALGORITHM)


def decoder_token(token: str) -> dict:
    return jwt.decode(token, cle_de_signature(), algorithms=[ALGORITHM])


def jeton_pour(user) -> str:
    """Jeton de session. `ver` = version des sessions du compte : l'incrémenter révoque
    tous les jetons déjà émis (changement de mot de passe, « déconnecter partout »)."""
    return create_token({"sub": str(user.id), "role": user.role, "ver": user.token_version or 0})


def reponse_connexion(user) -> dict:
    return {"access_token": jeton_pour(user), "token_type": "bearer", "user": user_to_dict(user)}


def utilisateur_depuis_jeton(token: str, db: Session):
    """Utilisateur actif correspondant au jeton, ou None (jeton invalide, expiré ou révoqué)."""
    try:
        payload = decoder_token(token)
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        return None
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        return None
    if int(payload.get("ver", 0)) != (user.token_version or 0):
        return None
    return user


def user_to_dict(user):
    """Seule représentation d'un utilisateur renvoyée par l'API (jamais le hash du mot de passe,
    le jeton FCM ni les URL des pièces justificatives)."""
    return {
        "id": user.id, "email": user.email, "prenom": user.prenom,
        "nom": user.nom, "telephone": user.telephone or "",
        "role": user.role, "is_active": user.is_active,
        "documents_verified": user.documents_verified,
        "pieces_statut": getattr(user, "pieces_statut", None) or "aucune",
        "pieces_motif": getattr(user, "pieces_motif", None),
        "created_at": str(user.created_at) if user.created_at else None,
    }


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    user = utilisateur_depuis_jeton(token, db)
    if not user:
        raise HTTPException(status_code=401, detail="Token invalide ou expiré", headers={"WWW-Authenticate": "Bearer"})
    return user


def get_current_active_user(current_user=Depends(get_current_user)):
    if not current_user.is_active:
        raise HTTPException(400, "Compte désactivé")
    return current_user


def get_admin_user(current_user=Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(403, "Accès admin requis")
    return current_user


# ── Codes à usage unique (stockés en base, jamais en clair) ──
def _empreinte(email: str, objet: str, code: str) -> str:
    message = f"{objet}:{email}:{code}".encode()
    return hmac.new(cle_de_signature().encode(), message, hashlib.sha256).hexdigest()


def _maintenant():
    return datetime.now(timezone.utc)


def _creer_code(db: Session, email: str, objet: str, donnees: Optional[dict] = None) -> str:
    from services.email_service import generer_otp
    # Un seul code actif par email et par objet : les précédents sont invalidés.
    db.query(CodeVerification).filter(
        CodeVerification.email == email, CodeVerification.objet == objet,
        CodeVerification.utilise_le.is_(None),
    ).update({"utilise_le": _maintenant()}, synchronize_session=False)
    code = generer_otp(6)
    db.add(CodeVerification(
        email=email, objet=objet, code_hash=_empreinte(email, objet, code), donnees=donnees or {},
        essais=0, expire_le=_maintenant() + timedelta(minutes=settings.CODE_VERIFICATION_MINUTES),
    ))
    db.commit()
    return code


def _consommer_code(db: Session, email: str, objet: str, code: str) -> CodeVerification:
    """Vérifie le code ; lève une HTTPException explicite sinon. Le code est consommé s'il est bon."""
    enreg = (
        db.query(CodeVerification)
        .filter(CodeVerification.email == email, CodeVerification.objet == objet,
                CodeVerification.utilise_le.is_(None))
        .order_by(CodeVerification.id.desc())
        .with_for_update()
        .first()
    )
    if not enreg:
        raise HTTPException(400, "Aucune demande en cours pour cet email. Recommencez.")
    if _maintenant() > enreg.expire_le:
        enreg.utilise_le = _maintenant()
        db.commit()
        raise HTTPException(400, "Code expiré. Recommencez.")
    if enreg.essais >= settings.CODE_VERIFICATION_ESSAIS_MAX:
        enreg.utilise_le = _maintenant()
        db.commit()
        raise HTTPException(429, "Trop d'essais. Demandez un nouveau code.")
    if not hmac.compare_digest(enreg.code_hash, _empreinte(email, objet, (code or "").strip())):
        enreg.essais += 1
        restants = settings.CODE_VERIFICATION_ESSAIS_MAX - enreg.essais
        if restants <= 0:
            enreg.utilise_le = _maintenant()
        db.commit()
        if restants <= 0:
            raise HTTPException(429, "Trop d'essais. Demandez un nouveau code.")
        raise HTTPException(400, f"Code incorrect ({restants} essai(s) restant(s))")
    enreg.utilise_le = _maintenant()
    return enreg


def _verifier_mot_de_passe(mdp: str):
    if len(mdp or "") < MOT_DE_PASSE_MIN:
        raise HTTPException(400, f"Mot de passe trop court (min {MOT_DE_PASSE_MIN} caractères)")


# ── ÉTAPE 1 : Demander OTP ──
@router.post("/register/request-otp")
async def request_otp(
    request: Request,
    email: str = Form(...), mot_de_passe: str = Form(...),
    nom: str = Form(...), prenom: str = Form(...),
    telephone: Optional[str] = Form(None),
    role: str = Form("usager"),
    db: Session = Depends(get_db)
):
    from services.email_service import envoyer_otp
    email = email.lower().strip()
    limiter(db, request, "otp", email)
    noter(db, "otp", request, email)
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(400, "Un compte existe déjà avec cet email")
    _verifier_mot_de_passe(mot_de_passe)
    code = _creer_code(db, email, OBJET_INSCRIPTION, {
        "prenom": prenom.strip(), "nom": nom.strip(), "telephone": telephone,
        # Le mot de passe est haché dès maintenant : il n'est jamais stocké en clair.
        "hashed_password": hash_password(mot_de_passe),
        "role": role if role in ["usager", "proprietaire"] else "usager",
    })
    sent = await envoyer_otp(email, prenom, code)
    if not sent:
        raise HTTPException(503, "Impossible d'envoyer le code de vérification pour le moment. Réessayez plus tard.")
    return {"message": "Code envoyé", "email_sent": True}


# ── ÉTAPE 2 : Vérifier OTP et créer compte ──
@router.post("/register/verify-otp")
async def verify_otp(
    request: Request,
    email: str = Form(...),
    code: str = Form(...),
    db: Session = Depends(get_db)
):
    from services.email_service import envoyer_bienvenue
    email = email.lower().strip()
    limiter(db, request, "code", email)
    noter(db, "code", request, email)
    enreg = _consommer_code(db, email, OBJET_INSCRIPTION, code)
    data = enreg.donnees or {}
    if db.query(User).filter(User.email == email).first():
        db.commit()
        raise HTTPException(400, "Un compte existe déjà avec cet email")
    user = User(
        email=email, hashed_password=data["hashed_password"],
        nom=data["nom"], prenom=data["prenom"],
        telephone=data.get("telephone"), role=data.get("role", "usager"),
        is_active=True, is_verified=True, documents_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    journaliser(db, user, "compte.cree", "user", user.id, {"methode": "code email"}, request)
    await envoyer_bienvenue(email, data["prenom"])
    return reponse_connexion(user)


# ── Inscription directe sans code : développement uniquement ──
@router.post("/register")
def register(
    email: str = Form(...), mot_de_passe: str = Form(...),
    nom: str = Form(...), prenom: str = Form(...),
    telephone: Optional[str] = Form(None),
    role: str = Form("usager"),
    db: Session = Depends(get_db)
):
    if not settings.ALLOW_REGISTER_WITHOUT_OTP:
        raise HTTPException(403, "L'inscription nécessite la vérification de l'email par code.")
    if db.query(User).filter(User.email == email.lower()).first():
        raise HTTPException(400, "Un compte existe déjà avec cet email")
    if role not in ["usager", "proprietaire"]:
        role = "usager"
    _verifier_mot_de_passe(mot_de_passe)
    user = User(
        email=email.lower().strip(), hashed_password=hash_password(mot_de_passe),
        nom=nom.strip(), prenom=prenom.strip(), telephone=telephone, role=role,
        is_active=True, documents_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return reponse_connexion(user)


@router.post("/login")
def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email = form_data.username.lower().strip()
    limiter(db, request, "login", email)
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        noter(db, "login", request, email)
        raise HTTPException(401, "Email ou mot de passe incorrect", headers={"WWW-Authenticate": "Bearer"})
    if not user.is_active:
        raise HTTPException(403, "Compte désactivé")
    oublier(db, "login", email)
    return reponse_connexion(user)


# ── Connexion / inscription automatique via Google ou Apple ──
# Le client Flutter s'authentifie d'abord auprès de Firebase Auth (Google/Apple), puis
# envoie ici le jeton d'ID Firebase. On le vérifie côté serveur, on retrouve ou on crée
# le compte, et on renvoie notre propre JWT.
FOURNISSEURS_SOCIAUX = {"google.com", "apple.com"}


def _verifier_jeton_firebase(id_token: str) -> dict:
    from firebase_admin import auth as firebase_auth
    return firebase_auth.verify_id_token(id_token)


@router.post("/social-login")
def social_login(id_token: str = Form(...), db: Session = Depends(get_db)):
    try:
        decoded = _verifier_jeton_firebase(id_token)
    except Exception:
        raise HTTPException(401, "Jeton d'authentification invalide ou expiré")

    email = decoded.get("email")
    if not email:
        raise HTTPException(400, "Aucun email associé à ce compte")
    # Sans email vérifié par le fournisseur, rattacher le compte permettrait de prendre
    # le contrôle d'un compte REZI existant portant cet email.
    if not decoded.get("email_verified"):
        raise HTTPException(401, "Email non vérifié par le fournisseur")
    fournisseur = (decoded.get("firebase") or {}).get("sign_in_provider")
    if fournisseur not in FOURNISSEURS_SOCIAUX:
        raise HTTPException(401, "Fournisseur de connexion non autorisé")

    nom_complet = (decoded.get("name") or "").strip()
    parties = nom_complet.split(" ", 1) if nom_complet else []
    prenom = parties[0] if parties else "Utilisateur"
    nom = parties[1] if len(parties) > 1 else "REZI"

    user = db.query(User).filter(User.email == email.lower()).first()
    if not user:
        user = User(
            email=email.lower(), nom=nom, prenom=prenom,
            hashed_password=hash_password(str(uuid.uuid4())),  # mot de passe aléatoire, jamais utilisé
            is_verified=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    if not user.is_active:
        raise HTTPException(403, "Compte désactivé")
    return reponse_connexion(user)


def _compte_social(db: Session, email: str, prenom: str, nom: str):
    user = db.query(User).filter(User.email == email.lower()).first()
    if not user:
        user = User(email=email.lower(), prenom=(prenom or "Utilisateur")[:100], nom=(nom or "REZI")[:100],
                    hashed_password=hash_password(str(uuid.uuid4())),   # mot de passe aléatoire, jamais utilisé
                    is_verified=True)
        db.add(user)
        db.commit()
        db.refresh(user)
    if not user.is_active:
        raise HTTPException(403, "Compte désactivé")
    return user


@router.get("/fournisseurs")
def fournisseurs():
    """Boutons de connexion à afficher (identifiants publics seulement)."""
    return {"google": settings.GOOGLE_CLIENT_IDS[0] if settings.GOOGLE_CLIENT_IDS else None,
            "apple": settings.APPLE_CLIENT_IDS[0] if settings.APPLE_CLIENT_IDS else None}


@router.post("/google")
def connexion_google(request: Request, id_token: str = Form(..., max_length=5000), db: Session = Depends(get_db)):
    """« Continuer avec Google » : jeton d'identité Google → compte REZI (créé à la première connexion)."""
    from services.connexion_sociale import verifier
    limiter(db, request, "social")
    noter(db, "social", request)
    info = verifier("google", id_token)
    user = _compte_social(db, info["email"], info["prenom"], info["nom"])
    journaliser(db, user, "connexion.google", "user", user.id, None, request)
    return reponse_connexion(user)


@router.post("/apple")
def connexion_apple(request: Request, id_token: str = Form(..., max_length=5000), prenom: Optional[str] = Form(None, max_length=100),
                    nom: Optional[str] = Form(None, max_length=100), db: Session = Depends(get_db)):
    """« Continuer avec Apple » : Apple ne transmet le nom qu'à la toute première connexion (hors jeton)."""
    from services.connexion_sociale import verifier
    limiter(db, request, "social")
    noter(db, "social", request)
    info = verifier("apple", id_token)
    user = _compte_social(db, info["email"], (prenom or "").strip(), (nom or "").strip())
    journaliser(db, user, "connexion.apple", "user", user.id, None, request)
    return reponse_connexion(user)


@router.get("/me")
def me(current_user=Depends(get_current_active_user)):
    return user_to_dict(current_user)


@router.put("/me")
def update_me(
    nom: Optional[str] = Form(None), prenom: Optional[str] = Form(None),
    telephone: Optional[str] = Form(None),
    current_user=Depends(get_current_active_user), db: Session = Depends(get_db)
):
    if nom:
        current_user.nom = nom.strip()
    if prenom:
        current_user.prenom = prenom.strip()
    if telephone:
        current_user.telephone = telephone
    db.commit()
    db.refresh(current_user)
    return user_to_dict(current_user)


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    email: str
    code: str
    nouveau_mot_de_passe: str


MESSAGE_REINITIALISATION = "Si un compte existe pour cet email, un code de réinitialisation vient d'y être envoyé."


@router.post("/forgot-password")
async def forgot_password(data: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    """Étape 1 : envoie un code. Le mot de passe actuel n'est PAS modifié."""
    from services.email_service import envoyer_code_reinitialisation
    email = data.email.lower().strip()
    limiter(db, request, "reset", email)
    noter(db, "reset", request, email)
    user = db.query(User).filter(User.email == email).first()
    if user and user.is_active:
        code = _creer_code(db, email, OBJET_REINITIALISATION)
        if not await envoyer_code_reinitialisation(email, user.prenom, code):
            logger.error("Code de réinitialisation non envoyé (email indisponible)")
    # Réponse identique que le compte existe ou non (pas de divulgation des comptes).
    return {"message": MESSAGE_REINITIALISATION, "etape_suivante": "reset-password"}


@router.post("/reset-password")
def reset_password(data: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    """Étape 2 : code + nouveau mot de passe. Toutes les sessions ouvertes sont fermées."""
    email = data.email.lower().strip()
    limiter(db, request, "code", email)
    noter(db, "code", request, email)
    _verifier_mot_de_passe(data.nouveau_mot_de_passe)
    _consommer_code(db, email, OBJET_REINITIALISATION, data.code)
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active:
        db.commit()
        raise HTTPException(400, "Aucune demande en cours pour cet email. Recommencez.")
    user.hashed_password = hash_password(data.nouveau_mot_de_passe)
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    journaliser(db, user, "compte.mot_de_passe_reinitialise", "user", user.id, None, request)
    return {"message": "Mot de passe modifié. Vous pouvez vous connecter."}


@router.post("/change-password")
async def change_password(
    request: Request,
    current_user=Depends(get_current_active_user), db: Session = Depends(get_db)
):
    # Accepte un formulaire (site web) ou du JSON (application Flutter).
    if (request.headers.get("content-type") or "").startswith("application/json"):
        corps = await request.json()
    else:
        corps = dict(await request.form())
    ancien = corps.get("ancien_mot_de_passe") or ""
    nouveau = corps.get("nouveau_mot_de_passe") or ""
    if not verify_password(ancien, current_user.hashed_password):
        raise HTTPException(400, "Ancien mot de passe incorrect")
    _verifier_mot_de_passe(nouveau)
    current_user.hashed_password = hash_password(nouveau)
    # Les autres appareils sont déconnectés ; celui-ci reçoit un nouveau jeton.
    current_user.token_version = (current_user.token_version or 0) + 1
    db.commit()
    db.refresh(current_user)
    journaliser(db, current_user, "compte.mot_de_passe_change", "user", current_user.id, None, request)
    return {"message": "Mot de passe modifié avec succès", **reponse_connexion(current_user)}


@router.post("/logout-all")
def deconnecter_partout(current_user=Depends(get_current_active_user), db: Session = Depends(get_db)):
    """Ferme toutes les sessions du compte (tous les appareils, y compris celui-ci)."""
    current_user.token_version = (current_user.token_version or 0) + 1
    db.commit()
    journaliser(db, current_user, "compte.deconnexion_partout", "user", current_user.id)
    return {"message": "Toutes les sessions ont été fermées"}
