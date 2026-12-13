"""CinetPay et PayDunya : une notification ne confirme jamais rien par son contenu ;
seule la vérification serveur-à-serveur (statut + montant) fait foi."""
import hashlib
import hmac

import pytest

from conftest import creer_utilisateur, creer_residence


@pytest.fixture
def reservation(client):
    _, proprio = creer_utilisateur(email="p2@rezi.ci", role="proprietaire")
    rid = creer_residence(client, proprio, prix=10003)
    _, loc = creer_utilisateur(email="l2@rezi.ci")
    r = client.post("/api/reservations/", headers=loc, json=dict(residence_id=rid, date_debut="2030-02-10", date_fin="2030-02-12"))
    assert r.status_code == 200, r.text
    return r.json()["id"], loc


def _live(settings, monkeypatch, **cles):
    monkeypatch.setattr(settings, "PAYMENT_MODE", "live")
    monkeypatch.setattr(settings, "CALLBACK_BASE_URL", "https://api.rezi.test")
    monkeypatch.setattr(settings, "APP_URL", "https://rezi.test")
    for k, v in cles.items():
        monkeypatch.setattr(settings, k, v)


def _cinetpay(settings, monkeypatch, secret=""):
    _live(settings, monkeypatch, CINETPAY_API_KEY="cle", CINETPAY_SITE_ID="123456", CINETPAY_SECRET_KEY=secret)


def test_agregateurs_proposes_seulement_si_configures(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "PAYMENT_MODE", "live")
    ops = {o["id"]: o["disponible"] for o in client.get("/api/paiements/operateurs").json()["operateurs"]}
    assert ops["cinetpay"] is False and ops["paydunya"] is False
    _cinetpay(settings, monkeypatch)
    ops = {o["id"]: o["disponible"] for o in client.get("/api/paiements/operateurs").json()["operateurs"]}
    assert ops["cinetpay"] is True and ops["paydunya"] is False


def test_webhooks_agregateurs_refuses_sans_configuration(client):
    assert client.post("/api/paiements/webhook/cinetpay", data={"cpm_trans_id": "x", "cpm_site_id": "1"}).status_code == 403
    assert client.post("/api/paiements/webhook/paydunya", data={"data[invoice][token]": "x"}).status_code == 403


def _initier_cinetpay(client, reservation, monkeypatch):
    import services.agregateurs as ag
    import services.mobile_money as mm
    vus = {}

    async def faux_init(numero, montant, reference, description, client=None):
        vus.update(montant=montant, reference=reference, client=client)
        return {"succes": True, "reference_externe": f"CINETPAY-{reference}", "payment_url": "https://checkout.cinetpay.com/x"}
    monkeypatch.setitem(mm.INITIATEURS, "cinetpay", faux_init)
    resa_id, h = reservation
    r = client.post("/api/paiements/initier", headers=h, json=dict(reservation_id=resa_id, operateur="cinetpay", numero_telephone="0700000000"))
    assert r.status_code == 200, r.text
    return r.json(), vus, ag


def test_cinetpay_montant_multiple_de_5_et_confirmation_par_verification(client, reservation, settings, monkeypatch):
    _cinetpay(settings, monkeypatch)
    p, vus, ag = _initier_cinetpay(client, reservation, monkeypatch)
    assert int(vus["montant"]) % 5 == 0 and p["payment_url"].startswith("https://checkout.cinetpay.com")
    assert vus["client"]["email"] == "l2@rezi.ci"
    ref, h = p["reference_interne"], reservation[1]
    statut = {"v": {"statut": "echoue"}}

    async def faux_statut(reference):
        assert reference == ref
        return statut["v"]
    monkeypatch.setattr(ag, "cinetpay_statut", faux_statut)
    notif = {"cpm_trans_id": ref, "cpm_site_id": "123456", "cpm_amount": str(int(p["montant_total"])), "cpm_result": "00"}
    # la notification dit « payé » mais CinetPay répond « en attente » : rien n'est confirmé
    statut["v"] = {"statut": "initie"}
    assert client.post("/api/paiements/webhook/cinetpay", data=notif).status_code == 200
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "initie"
    # mauvais site : refusé
    assert client.post("/api/paiements/webhook/cinetpay", data={**notif, "cpm_site_id": "999"}).status_code == 400
    # montant différent chez CinetPay : non confirmé
    statut["v"] = {"statut": "confirme", "montant": "5"}
    client.post("/api/paiements/webhook/cinetpay", data=notif)
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "initie"
    # accepté avec le bon montant : confirmé, réservation confirmée
    statut["v"] = {"statut": "confirme", "montant": str(int(p["montant_total"]))}
    client.post("/api/paiements/webhook/cinetpay", data=notif)
    paie = client.get("/api/paiements/mes-paiements", headers=h).json()[0]
    assert paie["statut"] == "confirme" and paie["reservation_statut"] == "confirmee"


def test_cinetpay_x_token_verifie_si_cle_secrete(client, reservation, settings, monkeypatch):
    _cinetpay(settings, monkeypatch, secret="secret-cp")
    p, _, ag = _initier_cinetpay(client, reservation, monkeypatch)

    async def faux_statut(reference):
        return {"statut": "confirme", "montant": str(int(p["montant_total"]))}
    monkeypatch.setattr(ag, "cinetpay_statut", faux_statut)
    notif = {"cpm_trans_id": p["reference_interne"], "cpm_site_id": "123456", "cpm_trans_date": "2030-02-01 10:00:00",
             "cpm_amount": str(int(p["montant_total"])), "cpm_currency": "XOF"}
    assert client.post("/api/paiements/webhook/cinetpay", data=notif, headers={"x-token": "faux"}).status_code == 401
    chaine = "".join(str(notif.get(k) or "") for k in ag.CHAMPS_XTOKEN)
    jeton = hmac.new(b"secret-cp", chaine.encode(), hashlib.sha256).hexdigest()
    assert client.post("/api/paiements/webhook/cinetpay", data=notif, headers={"x-token": jeton}).status_code == 200
    assert client.get("/api/paiements/mes-paiements", headers=reservation[1]).json()[0]["statut"] == "confirme"


def test_paydunya_notification_relit_la_facture(client, reservation, settings, monkeypatch):
    _live(settings, monkeypatch, PAYDUNYA_MASTER_KEY="m", PAYDUNYA_PRIVATE_KEY="p", PAYDUNYA_TOKEN="t")
    import services.agregateurs as ag
    import services.mobile_money as mm

    async def faux_init(numero, montant, reference, description, client=None):
        return {"succes": True, "reference_externe": "jeton-facture-1", "payment_url": "https://app.paydunya.com/checkout/x"}
    monkeypatch.setitem(mm.INITIATEURS, "paydunya", faux_init)
    resa_id, h = reservation
    p = client.post("/api/paiements/initier", headers=h, json=dict(reservation_id=resa_id, operateur="paydunya", numero_telephone="0500000000")).json()
    lus = []

    async def faux_statut(jeton):
        lus.append(jeton)
        return {"statut": "confirme", "montant": str(int(p["montant_total"]))}
    monkeypatch.setattr(ag, "paydunya_statut", faux_statut)
    # jeton inconnu : rien
    assert client.post("/api/paiements/webhook/paydunya", data={"data[invoice][token]": "inconnu"}).status_code == 200
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "initie"
    assert client.post("/api/paiements/webhook/paydunya", data={"data[invoice][token]": "jeton-facture-1", "data[status]": "completed"}).status_code == 200
    assert lus == ["jeton-facture-1"]
    assert client.get("/api/paiements/mes-paiements", headers=h).json()[0]["statut"] == "confirme"


def test_retour_renvoie_vers_le_site(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "APP_URL", "https://rezi.test")
    for methode in ("get", "post"):
        r = getattr(client, methode)("/api/paiements/retour/RZI-20300101-ABC", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "https://rezi.test/?paiement=RZI-20300101-ABC"
