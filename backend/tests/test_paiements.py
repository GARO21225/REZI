import hashlib
import hmac
import json
import time

import pytest

from conftest import creer_utilisateur, creer_residence


@pytest.fixture
def reservation(client):
    _, proprio = creer_utilisateur(email="p@rezi.ci", role="proprietaire")
    rid = creer_residence(client, proprio, prix=10000)
    uid, loc = creer_utilisateur(email="l@rezi.ci")
    r = client.post("/api/reservations/", headers=loc, json=dict(residence_id=rid, date_debut="2030-01-10", date_fin="2030-01-12"))
    assert r.status_code == 200, r.text
    return r.json()["id"], loc


def _initier(client, resa_id, h, operateur="wave"):
    return client.post("/api/paiements/initier", headers=h, json=dict(reservation_id=resa_id, operateur=operateur, numero_telephone="07 00 00 00 00"))


def test_initier_et_verifier_en_simulation(client, reservation):
    resa_id, h = reservation
    r = _initier(client, resa_id, h)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["simule"] is True and p["montant_total"] == 20200 and p["paiement_id"] == p["id"]
    r = client.get(f"/api/paiements/{p['paiement_id']}/statut", headers=h)
    assert r.json()["statut"] == "confirme" and r.json()["reservation_statut"] == "confirmee"
    # déjà payée
    assert _initier(client, resa_id, h).status_code == 400


def test_paiement_simule_jamais_confirme_hors_simulation(client, reservation, settings, monkeypatch):
    resa_id, h = reservation
    p = _initier(client, resa_id, h).json()
    monkeypatch.setattr(settings, "PAYMENT_MODE", "live")
    r = client.post(f"/api/paiements/verifier/{p['paiement_id']}", headers=h)
    assert r.json()["statut"] == "initie"


def test_paiement_desactive(client, reservation, settings, monkeypatch):
    resa_id, h = reservation
    monkeypatch.setattr(settings, "PAYMENT_MODE", "disabled")
    assert _initier(client, resa_id, h).status_code == 503
    ops = client.get("/api/paiements/operateurs").json()
    assert not any(o["disponible"] for o in ops["operateurs"])


def test_live_operateur_non_configure_refuse(client, reservation, settings, monkeypatch):
    resa_id, h = reservation
    monkeypatch.setattr(settings, "PAYMENT_MODE", "live")
    for op in ("orange_money", "mtn_momo", "wave", "moov_money"):
        assert _initier(client, resa_id, h, op).status_code == 503


@pytest.mark.parametrize("chemin,corps", [
    ("orange", {"status": "SUCCESS", "notif_token": "x", "txnid": "1"}),
    ("mtn", {"referenceId": "x", "status": "SUCCESSFUL"}),
    ("wave", {"client_reference": "x", "payment_status": "succeeded"}),
])
def test_webhooks_refuses_sans_configuration(client, chemin, corps):
    assert client.post(f"/api/paiements/webhook/{chemin}", json=corps).status_code == 403


def _wave_live(settings, monkeypatch):
    monkeypatch.setattr(settings, "PAYMENT_MODE", "live")
    monkeypatch.setattr(settings, "WAVE_API_KEY", "cle")
    monkeypatch.setattr(settings, "WAVE_WEBHOOK_SECRET", "secret-webhook")
    monkeypatch.setattr(settings, "CALLBACK_BASE_URL", "https://api.rezi.test")
    monkeypatch.setattr(settings, "APP_URL", "https://rezi.test")


def _creer_paiement_wave(client, resa_id, h, monkeypatch):
    import services.mobile_money as mm

    async def faux(numero, montant, reference, description):
        return {"succes": True, "reference_externe": "cos-123", "wave_launch_url": "https://pay.wave.com/x"}
    monkeypatch.setitem(mm.INITIATEURS, "wave", faux)
    r = _initier(client, resa_id, h)
    assert r.status_code == 200, r.text
    return r.json()


def _signer(corps: bytes, secret="secret-webhook", t=None):
    t = str(int(t or time.time()))
    return f"t={t},v1=" + hmac.new(secret.encode(), t.encode() + corps, hashlib.sha256).hexdigest()


def test_webhook_wave_signature_montant_et_rejeu(client, reservation, settings, monkeypatch):
    resa_id, h = reservation
    _wave_live(settings, monkeypatch)
    p = _creer_paiement_wave(client, resa_id, h, monkeypatch)
    ref = p["reference_interne"]

    def envoyer(donnees, signature=None):
        corps = json.dumps({"type": "checkout.session.completed", "data": donnees}).encode()
        return client.post("/api/paiements/webhook/wave", content=corps,
                           headers={"Content-Type": "application/json", "Wave-Signature": signature or _signer(corps)})

    ok = {"client_reference": ref, "payment_status": "succeeded", "amount": "20200", "currency": "XOF"}
    # signature fausse / clé fausse / horodatage trop ancien
    assert envoyer(ok, "t=1,v1=abc").status_code == 403
    corps = json.dumps({"type": "checkout.session.completed", "data": ok}).encode()
    assert client.post("/api/paiements/webhook/wave", content=corps, headers={"Wave-Signature": _signer(corps, "autre")}).status_code == 403
    assert client.post("/api/paiements/webhook/wave", content=corps, headers={"Wave-Signature": _signer(corps, t=time.time() - 3600)}).status_code == 403
    # montant inférieur : non confirmé
    assert envoyer({**ok, "amount": "100"}).status_code == 200
    assert client.get(f"/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "initie"
    # bon montant : confirmé
    assert envoyer(ok).status_code == 200
    paiement = client.get("/api/paiements/mes-paiements", headers=h).json()[0]
    assert paiement["statut"] == "confirme" and paiement["reservation_statut"] == "confirmee"
    # rejeu d'un échec après confirmation : ignoré
    assert envoyer({**ok, "payment_status": "cancelled"}).status_code == 200
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "confirme"


def test_webhook_orange_exige_jeton_de_notification(client, reservation, settings, monkeypatch):
    resa_id, h = reservation
    monkeypatch.setattr(settings, "PAYMENT_MODE", "live")
    monkeypatch.setattr(settings, "ORANGE_AUTHORIZATION_HEADER", "Basic x")
    monkeypatch.setattr(settings, "ORANGE_MERCHANT_KEY", "m")
    monkeypatch.setattr(settings, "CALLBACK_BASE_URL", "https://api.rezi.test")
    monkeypatch.setattr(settings, "APP_URL", "https://rezi.test")
    import services.mobile_money as mm

    async def faux(numero, montant, reference, description):
        return {"succes": True, "reference_externe": "pay-1", "jeton_notification": "jeton-secret", "payment_url": "https://x"}
    monkeypatch.setitem(mm.INITIATEURS, "orange_money", faux)
    assert _initier(client, resa_id, h, "orange_money").status_code == 200
    assert client.post("/api/paiements/webhook/orange", json={"status": "SUCCESS", "notif_token": "devine"}).status_code == 403
    assert client.post("/api/paiements/webhook/orange", json={"status": "SUCCESS"}).status_code == 403
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "initie"
    assert client.post("/api/paiements/webhook/orange", json={"status": "SUCCESS", "notif_token": "jeton-secret"}).status_code == 200
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "confirme"


def test_webhook_mtn_relit_le_statut_chez_mtn(client, reservation, settings, monkeypatch):
    resa_id, h = reservation
    monkeypatch.setattr(settings, "PAYMENT_MODE", "live")
    for k in ("MTN_MOMO_SUBSCRIPTION_KEY", "MTN_MOMO_USER_ID", "MTN_MOMO_API_KEY"):
        monkeypatch.setattr(settings, k, "x")
    import services.mobile_money as mm

    async def faux(numero, montant, reference, description):
        return {"succes": True, "reference_externe": "mtn-uuid"}
    monkeypatch.setitem(mm.INITIATEURS, "mtn_momo", faux)
    statut_mtn = {"statut": "initie"}

    async def faux_statut(ref):
        return statut_mtn
    monkeypatch.setattr(mm, "statut_mtn", faux_statut)
    assert _initier(client, resa_id, h, "mtn_momo").status_code == 200
    # le corps dit « SUCCESSFUL » mais MTN dit « en cours » : rien ne change
    client.post("/api/paiements/webhook/mtn", json={"referenceId": "mtn-uuid", "status": "SUCCESSFUL"})
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "initie"
    statut_mtn.update({"statut": "confirme", "montant": "20150"})  # mauvais montant
    client.post("/api/paiements/webhook/mtn", json={"referenceId": "mtn-uuid"})
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "initie"
    statut_mtn.update({"montant": "20300"})  # 20 000 + 1,5 %
    client.post("/api/paiements/webhook/mtn", json={"referenceId": "mtn-uuid"})
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "confirme"


def test_paiement_d_un_autre_utilisateur_invisible(client, reservation):
    resa_id, h = reservation
    p = _initier(client, resa_id, h).json()
    _, autre = creer_utilisateur(email="autre@rezi.ci")
    assert client.get(f"/api/paiements/{p['paiement_id']}/statut", headers=autre).status_code == 404
    assert _initier(client, resa_id, autre).status_code == 404
