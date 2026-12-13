"""Téléchargement de l'APK depuis notre serveur (/telecharger/android → /api/appli/android)."""
import os

from routers import appli


def test_apk_servie_depuis_le_serveur(client, tmp_path, monkeypatch):
    monkeypatch.setattr(appli.settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(appli, "_derniere_release", lambda: ("android-build9", "https://exemple/REZI.apk"))

    def faux_telechargement(url, cible):
        with open(cible, "wb") as f:
            f.write(b"PK" + b"0" * 200_000)
    monkeypatch.setattr(appli, "_telecharger", faux_telechargement)

    r = client.get("/api/appli/android")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/vnd.android.package-archive"
    assert 'filename="REZI.apk"' in r.headers["content-disposition"]
    assert os.path.isfile(tmp_path / "appli" / "REZI.apk")


def test_sans_copie_et_github_injoignable_renvoie_vers_github(client, tmp_path, monkeypatch):
    monkeypatch.setattr(appli.settings, "UPLOAD_DIR", str(tmp_path))

    def panne():
        raise OSError("réseau coupé")
    monkeypatch.setattr(appli, "_derniere_release", panne)
    r = client.get("/api/appli/android", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"].endswith("/releases/latest/download/REZI.apk")


def test_copie_gardee_si_github_injoignable(client, tmp_path, monkeypatch):
    monkeypatch.setattr(appli.settings, "UPLOAD_DIR", str(tmp_path))
    (tmp_path / "appli").mkdir()
    (tmp_path / "appli" / "REZI.apk").write_bytes(b"PK" + b"1" * 200_000)

    def panne():
        raise OSError("réseau coupé")
    monkeypatch.setattr(appli, "_derniere_release", panne)
    r = client.get("/api/appli/android")
    assert r.status_code == 200 and len(r.content) == 200_002
