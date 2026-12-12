"""Import automatique des infrastructures OpenStreetMap (avant : commande manuelle oubliée → carte vide)."""
from datetime import datetime, timedelta, timezone

ELEMENTS = [{"type": "node", "id": 101, "lat": 5.35, "lon": -3.98, "tags": {"amenity": "school", "name": "EPP Cocody"}},
            {"type": "node", "id": 102, "lat": 5.36, "lon": -3.99, "tags": {"amenity": "hospital", "name": "CHU de Cocody"}}]


def test_import_automatique_puis_mensuel(client, monkeypatch, settings, tmp_path):
    from modules.sig import osm
    from services import planificateur
    appels = []
    monkeypatch.setattr(settings, "INFRA_IMPORT_AUTO", True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(osm, "telecharger", lambda *a, **k: appels.append(1) or ELEMENTS)
    t0 = datetime(2027, 1, 1, tzinfo=timezone.utc)
    r = planificateur.infrastructures_si_besoin(t0)
    assert r["statut"] == "importé" and r["ajoutes"] == 2 and len(appels) == 1
    noms = {f["properties"]["nom"] for f in client.get("/api/sig/export?couche=poi").json()["features"]}
    assert {"EPP Cocody", "CHU de Cocody"} <= noms
    assert planificateur.infrastructures_si_besoin(t0 + timedelta(days=3))["statut"] == "à jour"
    assert len(appels) == 1
    r = planificateur.infrastructures_si_besoin(t0 + timedelta(days=31))        # mise à jour mensuelle
    assert r["statut"] == "importé" and r["ajoutes"] == 0 and r["deja_presents"] == 2


def test_echec_reessaye_plus_tard_sans_rien_casser(client, monkeypatch, settings, tmp_path):
    from modules.sig import osm
    from services import planificateur
    monkeypatch.setattr(settings, "INFRA_IMPORT_AUTO", True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    def panne(*a, **k):
        raise RuntimeError("Overpass indisponible")
    monkeypatch.setattr(osm, "telecharger", panne)
    t0 = datetime(2027, 1, 1, tzinfo=timezone.utc)
    assert planificateur.infrastructures_si_besoin(t0)["statut"] == "échec"
    assert planificateur.infrastructures_si_besoin(t0 + timedelta(hours=1))["statut"] == "à jour"   # pas d'acharnement
    monkeypatch.setattr(osm, "telecharger", lambda *a, **k: ELEMENTS)
    assert planificateur.infrastructures_si_besoin(t0 + timedelta(hours=7))["statut"] == "importé"


def test_desactive_pendant_les_tests_par_defaut(settings):
    from services import planificateur
    assert planificateur.infrastructures_si_besoin()["statut"] == "désactivé"
