"""Téléchargement de l'application Android depuis NOTRE serveur (même principe que rzi-camp).

`/telecharger/android` (nginx) → `GET /api/appli/android` : renvoie le fichier REZI.apk de la dernière
version publiée par la construction GitHub (.github/workflows/android.yml), gardé en copie sur le
serveur (uploads/appli/). Le téléphone ne voit que l'adresse du serveur REZI : pas de renvoi vers
GitHub, qui échouait chez certains (« le lien APK ne marche pas »).

- Copie locale vérifiée au plus toutes les 15 minutes ; nouvelle version → nouvelle copie.
- GitHub injoignable : la copie déjà présente est servie ; s'il n'y en a aucune, renvoi vers GitHub.
- Aucune clé : le dépôt est public (lecture seule de la dernière Release).
"""
import json
import logging
import os
import threading
import time

import httpx
from fastapi import APIRouter
from fastapi.responses import FileResponse, RedirectResponse

from config import settings

router = APIRouter()
log = logging.getLogger("rezi.appli")

DEPOT = os.getenv("APK_DEPOT", "GARO21225/REZI")
NOM = "REZI.apk"
VERIF_SECONDES = 15 * 60
TYPE_APK = "application/vnd.android.package-archive"
_verrou = threading.Lock()


def _dossier() -> str:
    d = os.path.join(settings.UPLOAD_DIR, "appli")
    os.makedirs(d, exist_ok=True)
    return d


def _lire_etat(chemin: str) -> dict:
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _derniere_release() -> tuple[str, str]:
    """(étiquette, adresse de téléchargement du fichier REZI.apk) de la dernière Release."""
    r = httpx.get(f"https://api.github.com/repos/{DEPOT}/releases/latest", timeout=10,
                  headers={"Accept": "application/vnd.github+json"})
    r.raise_for_status()
    rel = r.json()
    for a in rel.get("assets", []):
        if a.get("name") == NOM:
            return rel["tag_name"], a["browser_download_url"]
    raise LookupError("aucun fichier REZI.apk dans la dernière version publiée")


def _telecharger(url: str, cible: str) -> None:
    tmp = cible + ".partiel"
    with httpx.stream("GET", url, timeout=120, follow_redirects=True) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for morceau in r.iter_bytes(1 << 16):
                f.write(morceau)
    if os.path.getsize(tmp) < 100_000:   # une APK REZI fait plusieurs Mo : sinon page d'erreur
        os.remove(tmp)
        raise ValueError("fichier reçu trop petit pour être une APK")
    os.replace(tmp, cible)


def apk_a_jour() -> str | None:
    """Chemin de la copie locale (mise à jour si besoin), ou None s'il n'y en a aucune."""
    d = _dossier()
    fichier, etat_f = os.path.join(d, NOM), os.path.join(d, "etat.json")
    with _verrou:
        etat = _lire_etat(etat_f)
        present = os.path.isfile(fichier)
        if present and time.time() - etat.get("verifie", 0) < VERIF_SECONDES:
            return fichier
        try:
            tag, url = _derniere_release()
            if not present or etat.get("tag") != tag:
                _telecharger(url, fichier)
                log.info("APK Android mise en cache : %s", tag)
            etat = {"tag": tag, "verifie": time.time()}
            with open(etat_f, "w", encoding="utf-8") as f:
                json.dump(etat, f)
        except Exception as e:  # GitHub injoignable, pas encore de version…
            log.warning("APK Android : copie non mise à jour (%s)", e)
        return fichier if os.path.isfile(fichier) else None


@router.get("/android")
def telecharger_android():
    fichier = apk_a_jour()
    if not fichier:
        return RedirectResponse(f"https://github.com/{DEPOT}/releases/latest/download/{NOM}", status_code=302)
    return FileResponse(fichier, media_type=TYPE_APK, filename=NOM,
                        headers={"Cache-Control": "no-store"})
