"""Stockage des fichiers téléversés.

  - photos publiques : <UPLOAD_DIR>/photos, servies sous /uploads/photos ;
  - fichiers privés (documents de biens, de transactions) : <UPLOAD_DIR>/prive, JAMAIS servis
    directement : uniquement par une route qui vérifie les droits.
Le contenu est contrôlé (signature du format), pas seulement l'extension.
"""
import os
import uuid

from fastapi import HTTPException

from config import settings

SIGNATURES = {
    "jpg": [b"\xff\xd8\xff"], "jpeg": [b"\xff\xd8\xff"], "png": [b"\x89PNG\r\n\x1a\n"],
    "webp": [b"RIFF"], "pdf": [b"%PDF-"], "glb": [b"glTF"],
}
IMAGES = ("jpg", "jpeg", "png", "webp")
DOCUMENTS = ("pdf", "jpg", "jpeg", "png", "webp")


def _lire(upload, extensions, max_mo=None):
    ext = (upload.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in extensions:
        raise HTTPException(400, f"Format non autorisé : {ext} ({', '.join(extensions)})")
    max_octets = (max_mo or settings.UPLOAD_MAX_MO) * 1024 * 1024
    contenu = upload.file.read(max_octets + 1)
    if len(contenu) > max_octets:
        raise HTTPException(413, f"Fichier trop volumineux (maximum {max_mo or settings.UPLOAD_MAX_MO} Mo)")
    if not any(contenu.startswith(s) for s in SIGNATURES[ext]) or (ext == "webp" and contenu[8:12] != b"WEBP"):
        raise HTTPException(400, "Le contenu du fichier ne correspond pas à son format")
    return ext, contenu


def enregistrer_public(upload, extensions=IMAGES, max_mo=None) -> str:
    ext, contenu = _lire(upload, extensions, max_mo)
    dossier = os.path.join(settings.UPLOAD_DIR, "photos")
    os.makedirs(dossier, exist_ok=True)
    nom = f"{uuid.uuid4()}.{ext}"
    with open(os.path.join(dossier, nom), "wb") as f:
        f.write(contenu)
    chemin = f"uploads/photos/{nom}"
    return f"{settings.PUBLIC_BASE_URL}/{chemin}" if settings.PUBLIC_BASE_URL else f"/{chemin}"


def enregistrer_prive(upload, sous_dossier: str, extensions=DOCUMENTS, max_mo=None):
    """(chemin interne relatif, taille). Le fichier n'est accessible par aucune URL publique."""
    ext, contenu = _lire(upload, extensions, max_mo)
    dossier = os.path.join(settings.UPLOAD_DIR, "prive", sous_dossier)
    os.makedirs(dossier, exist_ok=True)
    nom = f"{uuid.uuid4()}.{ext}"
    with open(os.path.join(dossier, nom), "wb") as f:
        f.write(contenu)
    return f"prive/{sous_dossier}/{nom}", len(contenu)


def chemin_absolu(chemin_relatif: str) -> str:
    racine = os.path.realpath(os.path.join(settings.UPLOAD_DIR, "prive"))
    complet = os.path.realpath(os.path.join(settings.UPLOAD_DIR, chemin_relatif))
    if not complet.startswith(racine + os.sep):
        raise HTTPException(404, "Fichier introuvable")
    return complet
