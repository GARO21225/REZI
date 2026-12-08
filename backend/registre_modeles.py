"""
Charge TOUS les modèles SQLAlchemy (models/*.py et modules/*/models.py).

Indispensable dans tout processus qui n'importe pas l'application FastAPI (worker Celery,
scripts) : sans cela, une clé étrangère vers une table dont le modèle n'est pas chargé fait
échouer l'écriture (NoReferencedTableError). La liste est trouvée automatiquement : un
nouveau module métier est pris en compte sans rien modifier ici.
"""
import importlib
import pkgutil
from pathlib import Path

_RACINE = Path(__file__).resolve().parent


def charger() -> list:
    noms = [f"models.{m.name}" for m in pkgutil.iter_modules([str(_RACINE / "models")])]
    noms += [f"modules.{d.name}.models" for d in sorted((_RACINE / "modules").iterdir())
             if (d / "models.py").exists()]
    for nom in noms:
        importlib.import_module(nom)
    return noms
