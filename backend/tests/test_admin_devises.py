from datetime import datetime, timedelta
from decimal import Decimal

from conftest import creer_utilisateur, PNG


def _residence(client, h, prix="100", devise="EUR"):
    r = client.post("/api/residences/", headers=h, data=dict(titre="Villa EUR", adresse="Assinie", latitude="5.1", longitude="-3.4",
                    type_logement="villa", prix_par_nuit=prix, capacite="4", devise=devise),
                    files={"photo_facade": ("f.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    return r.json()


def test_montants_exacts_et_devise(client):
    _, hp = creer_utilisateur(email="p@rezi.ci")
    r = _residence(client, hp, prix="99.99", devise="eur")
    assert r["devise"] == "EUR" and r["prix_par_nuit"] == 99.99
    _, hl = creer_utilisateur(email="l@rezi.ci")
    resa = client.post("/api/reservations/", headers=hl, json=dict(residence_id=r["id"], date_debut="2030-01-10", date_fin="2030-01-13")).json()
    assert resa["prix_total"] == 299.97 and resa["devise"] == "EUR"   # 3 × 99,99 exactement (pas 299.96999…)
    assert client.post("/api/residences/", headers=hp, data=dict(titre="t", adresse="a", latitude="5", longitude="-4",
                       type_logement="studio", prix_par_nuit="10", devise="GBP"),
                       files={"photo_facade": ("f.png", PNG, "image/png")}).status_code == 400


def test_paiement_converti_en_xof_au_taux_admin(client):
    _, hp = creer_utilisateur(email="p@rezi.ci")
    _, admin = creer_utilisateur(email="admin@rezi.ci", role="admin")
    r = _residence(client, hp, prix="100", devise="EUR")
    _, hl = creer_utilisateur(email="l@rezi.ci")
    resa = client.post("/api/reservations/", headers=hl, json=dict(residence_id=r["id"], date_debut="2030-01-10", date_fin="2030-01-12")).json()
    corps = dict(reservation_id=resa["id"], operateur="wave", numero_telephone="0700000000")
    # sans taux connu : refus explicite, pas de conversion inventée
    assert client.post("/api/paiements/initier", headers=hl, json=corps).status_code == 400
    assert client.post("/api/devises/taux", headers=hl, json={"devise": "EUR", "taux_xof": "655.957"}).status_code == 403
    assert client.post("/api/devises/taux", headers=admin, json={"devise": "EUR", "taux_xof": "655.957", "source": "parité fixe"}).status_code == 200
    assert {d["devise"]: d["taux_xof"] for d in client.get("/api/devises/").json()}["EUR"] == 655.957
    p = client.post("/api/paiements/initier", headers=hl, json=corps).json()
    # 200 € × 655,957 = 131 191,4 → 131 191 FCFA ; frais Wave 1 % = 1 312 FCFA
    assert p["montant"] == 131191 and p["frais"] == 1312 and p["montant_total"] == 132503
    assert p["devise_origine"] == "EUR" and p["montant_origine"] == 200 and p["taux_change"] == 655.957


def test_frais_arrondis_au_franc(client):
    from services.mobile_money import calculer_frais
    assert calculer_frais(Decimal("20000"), "mtn_momo") == Decimal("300")
    assert calculer_frais(Decimal("33333"), "orange_money") == Decimal("667")   # 666,66 → 667


def test_administration_et_journal(client):
    uid, h = creer_utilisateur(email="u@rezi.ci")
    aid, admin = creer_utilisateur(email="admin@rezi.ci", role="admin")
    assert client.get("/api/admin/stats", headers=h).status_code == 403
    assert client.patch(f"/api/admin/utilisateurs/{uid}", headers=admin, json={"role": "chef"}).status_code == 400
    r = client.patch(f"/api/admin/utilisateurs/{uid}", headers=admin, json={"role": "proprietaire", "documents_verified": True})
    assert r.status_code == 200 and r.json()["role"] == "proprietaire" and r.json()["documents_verified"] is True
    assert client.get("/api/auth/me", headers=h).status_code == 401          # nouveau rôle : reconnexion
    assert client.patch(f"/api/admin/utilisateurs/{aid}", headers=admin, json={"is_active": False}).status_code == 400
    client.patch(f"/api/admin/utilisateurs/{uid}", headers=admin, json={"is_active": False})
    assert client.post("/api/auth/login", data=dict(username="u@rezi.ci", password="motdepasse")).status_code == 403
    stats = client.get("/api/admin/stats", headers=admin).json()
    assert stats["utilisateurs"]["total"] == 2 and stats["utilisateurs"]["actifs"] == 1
    journal = client.get(f"/api/admin/journal?objet_type=user&objet_id={uid}", headers=admin).json()
    assert [j["action"] for j in journal] == ["utilisateur.modifie", "utilisateur.modifie"]
    assert journal[1]["details"]["avant"]["role"] == "usager" and journal[1]["acteur_id"] == aid


def test_journal_des_paiements_et_moderation_avis(client):
    from database import SessionLocal
    from models.reservation import Reservation
    _, hp = creer_utilisateur(email="p@rezi.ci")
    _, admin = creer_utilisateur(email="admin@rezi.ci", role="admin")
    r = _residence(client, hp, prix="10000", devise="XOF")
    uid, hl = creer_utilisateur(email="l@rezi.ci")
    resa = client.post("/api/reservations/", headers=hl, json=dict(residence_id=r["id"], date_debut="2030-01-10", date_fin="2030-01-12")).json()
    p = client.post("/api/paiements/initier", headers=hl, json=dict(reservation_id=resa["id"], operateur="wave", numero_telephone="0700000000")).json()
    client.get(f"/api/paiements/{p['paiement_id']}/statut", headers=hl)
    j = client.get("/api/admin/journal?action=paiement", headers=admin).json()
    assert j[0]["action"] == "paiement.confirme" and j[0]["details"]["simule"] is True
    # les paiements simulés ne comptent pas dans l'encaissé
    assert client.get("/api/admin/stats", headers=admin).json()["paiements"]["montant_encaisse_xof"] == 0
    db = SessionLocal()
    db.add(Reservation(usager_id=uid, residence_id=r["id"], date_debut=datetime.now() - timedelta(days=4),
                       date_fin=datetime.now() - timedelta(days=2), prix_total=1, statut="terminee"))
    db.commit()
    db.close()
    avis_id = client.post(f"/api/residences/{r['id']}/avis", headers=hl, json={"note": 1, "texte": "Insultes"}).json()["id"]
    assert client.patch(f"/api/admin/avis/{avis_id}", headers=admin, json={"publie": False, "motif": "injurieux"}).status_code == 200
    assert client.get(f"/api/residences/{r['id']}/avis").json() == []
    assert client.get(f"/api/residences/{r['id']}").json()["nb_avis"] == 0
