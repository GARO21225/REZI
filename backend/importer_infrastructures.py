"""
Importe les infrastructures RÉELLES de la Côte d'Ivoire (OpenStreetMap, licence ODbL) dans REZI, comme couche
publique : écoles, santé, marchés, commerces, banques, lieux de culte, sécurité, mairies, transports, loisirs.

Sur le serveur :
    docker compose exec backend python importer_infrastructures.py
    docker compose exec backend python importer_infrastructures.py --fichier export_overpass.json   (fichier déjà téléchargé)

Ré-exécutable (mise à jour mensuelle par exemple) : aucun point déjà importé n'est ajouté deux fois ; rien n'est
supprimé. Les données apparaissent sur la carte (« Infrastructures ») et autour de chaque bien.
"""
import argparse
import json
import sys

import registre_modeles

registre_modeles.charger()

from database import SessionLocal  # noqa: E402
from modules.sig import osm  # noqa: E402


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--fichier", help="réponse Overpass déjà téléchargée (JSON)")
    args = a.parse_args()
    if args.fichier:
        with open(args.fichier, encoding="utf-8") as f:
            elements = json.load(f).get("elements", [])
    else:
        print("Téléchargement depuis OpenStreetMap (Overpass)… quelques minutes.")
        elements = osm.telecharger()
    print(f"{len(elements)} objet(s) reçu(s)")
    db = SessionLocal()
    try:
        r = osm.importer(db, elements)
    finally:
        db.close()
    print(f"Ajoutés : {r['ajoutes']} · déjà présents : {r['deja_presents']} · non retenus : {r['ignores']}")
    print(f"Source affichée : {osm.SOURCE_OSM}")


if __name__ == "__main__":
    sys.exit(main())
