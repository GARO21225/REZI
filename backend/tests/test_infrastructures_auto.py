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


def test_etat_visible_pour_le_diagnostic(client, monkeypatch, settings, tmp_path):
    """/api/sig/infrastructures/etat : nombre en base et résultat du dernier import (échec compris)."""
    from modules.sig import osm
    from services import planificateur
    monkeypatch.setattr(settings, "INFRA_IMPORT_AUTO", True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    assert client.get("/api/sig/infrastructures/etat").json()["total"] == 0

    def panne(*a, **k):
        raise RuntimeError("Overpass indisponible")
    monkeypatch.setattr(osm, "telecharger", panne)
    planificateur.infrastructures_si_besoin(datetime(2027, 1, 1, tzinfo=timezone.utc))
    e = client.get("/api/sig/infrastructures/etat").json()
    assert e["total"] == 0 and e["dernier_import"]["statut"] == "échec" and "Overpass" in e["dernier_import"]["erreur"]
    monkeypatch.setattr(osm, "telecharger", lambda *a, **k: ELEMENTS)
    planificateur.infrastructures_si_besoin(datetime(2027, 1, 2, tzinfo=timezone.utc))
    e = client.get("/api/sig/infrastructures/etat").json()
    assert e["total"] == 2 and e["par_categorie"] == {"ecole": 1, "sante": 1} and e["dernier_import"]["ajoutes"] == 2


def test_serveurs_overpass_de_secours(monkeypatch):
    import httpx
    from modules.sig import osm
    appels = []

    class Rep:
        def __init__(self, ok): self.ok = ok
        def raise_for_status(self):
            if not self.ok:
                raise httpx.HTTPStatusError("504", request=None, response=None)
        def json(self): return {"elements": ELEMENTS}

    monkeypatch.setattr(httpx, "post", lambda url, **k: appels.append(url) or Rep(len(appels) > 1))
    assert len(osm.telecharger()) == 2 and appels[0] == osm.OVERPASS and appels[1] != osm.OVERPASS
