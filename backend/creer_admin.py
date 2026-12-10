"""
Création (ou promotion) d'un compte administrateur REZI, à lancer sur le serveur :

    docker compose exec backend python creer_admin.py

Le mot de passe est demandé sans être affiché ni écrit dans l'historique du terminal
(jamais en argument de commande). Si l'adresse existe déjà, le compte est promu
administrateur après confirmation, et son mot de passe n'est changé que si on le demande.
L'action est inscrite au journal d'audit.
"""
import getpass
import sys

from email_validator import EmailNotValidError, validate_email

MIN_MDP = 10


def demander(question: str, obligatoire: bool = True) -> str:
    while True:
        v = input(question).strip()
        if v or not obligatoire:
            return v
        print("  → obligatoire")


def demander_mot_de_passe() -> str:
    while True:
        mdp = getpass.getpass(f"Mot de passe ({MIN_MDP} caractères minimum, non affiché) : ")
        if len(mdp) < MIN_MDP:
            print(f"  → trop court ({len(mdp)} caractères)")
            continue
        if getpass.getpass("Le même, encore une fois : ") != mdp:
            print("  → les deux saisies diffèrent")
            continue
        return mdp


def creer_ou_promouvoir(db, email: str, prenom: str, nom: str, mot_de_passe: str | None, telephone: str = None):
    """Renvoie (utilisateur, 'cree' | 'promu'). Ne supprime ni ne modifie rien d'autre."""
    from models.user import User
    from routers.auth import hash_password
    from services.audit import journaliser

    u = db.query(User).filter(User.email == email).first()
    if u:
        u.role, u.is_active, u.is_verified = "admin", True, True
        if mot_de_passe:
            u.hashed_password = hash_password(mot_de_passe)
            u.token_version = (u.token_version or 0) + 1   # ferme les sessions ouvertes avec l'ancien
        etat = "promu"
    else:
        u = User(email=email, prenom=prenom, nom=nom, telephone=telephone or None, role="admin",
                 is_active=True, is_verified=True, hashed_password=hash_password(mot_de_passe))
        db.add(u)
        etat = "cree"
    db.commit()
    db.refresh(u)
    journaliser(db, None, f"admin.{etat}_en_ligne_de_commande", "user", u.id, {"email": email})
    return u, etat


def main():
    from database import SessionLocal
    from models.user import User

    print("── Compte administrateur REZI ──")
    try:
        email = validate_email(demander("E-mail : "), check_deliverability=False).normalized.lower()
    except EmailNotValidError as e:
        sys.exit(f"Adresse invalide : {e}")
    db = SessionLocal()
    try:
        existant = db.query(User).filter(User.email == email).first()
        if existant:
            print(f"Ce compte existe déjà ({existant.prenom} {existant.nom}, rôle « {existant.role} »).")
            if demander("Le rendre administrateur ? (oui/non) : ").lower() != "oui":
                sys.exit("Rien n'a été modifié.")
            mdp = demander_mot_de_passe() if demander("Changer aussi son mot de passe ? (oui/non) : ").lower() == "oui" else None
            u, etat = creer_ou_promouvoir(db, email, existant.prenom, existant.nom, mdp)
        else:
            prenom = demander("Prénom : ")
            nom = demander("Nom : ")
            telephone = demander("Téléphone (facultatif) : ", obligatoire=False)
            mdp = demander_mot_de_passe()
            u, etat = creer_ou_promouvoir(db, email, prenom, nom, mdp, telephone)
        print(f"✅ Compte administrateur {'créé' if etat == 'cree' else 'mis à jour'} : {u.email} (n° {u.id})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
