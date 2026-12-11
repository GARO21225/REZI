"""La migration 006 amène toute base existante au schéma des modèles, sans perte de données."""
import os

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from conftest import alembic_upgrade, creer_base, supprimer_base, _SUFFIXE

FIXTURE_B = os.path.join(os.path.dirname(__file__), "fixtures", "schema_etat_b_create_all.sql")


def ecarts(url):
    from database import Base
    from models import user, residence, reservation, paiement, message, verification, securite, notification, devise, audit  # noqa: F401
    from modules.organisations import models as _m_org  # noqa: F401
    from modules.biens import models as _m_biens  # noqa: F401
    from modules.crm import models as _m_crm  # noqa: F401
    from modules.transactions import models as _m_tx  # noqa: F401
    from modules.patrimoine import models as _m_pat  # noqa: F401
    from modules.sig import models as _m_sig  # noqa: F401
    eng = sa.create_engine(url)
    from geoalchemy2.alembic_helpers import include_object
    with eng.connect() as c:
        diffs = compare_metadata(MigrationContext.configure(c, opts={"include_object": include_object}), Base.metadata)
    eng.dispose()
    return diffs


@pytest.fixture
def base_jetable():
    noms = []

    def fabrique(suffixe):
        nom = f"rezi_test_{_SUFFIXE}_{suffixe}"
        noms.append(nom)
        return creer_base(nom)

    yield fabrique
    for n in noms:
        supprimer_base(n)


def test_base_neuve_identique_aux_modeles(base_jetable):
    url = base_jetable("neuve")
    alembic_upgrade(url)
    assert ecarts(url) == []


def _donnees_etat_a(c):
    c.execute(sa.text("INSERT INTO users (id, email, nom, prenom, hashed_password, role) VALUES "
                      "(1,'a@x.ci','A','Aa','h','proprietaire'), (2,'b@x.ci','B','Bb','h','usager')"))
    c.execute(sa.text("INSERT INTO residences (id, proprietaire_id, titre, prix_par_nuit) VALUES (1, 1, 'Villa', 50000)"))
    c.execute(sa.text("INSERT INTO reservations (id, residence_id, usager_id, date_debut, date_fin, nb_personnes, prix_total, statut) "
                      "VALUES (1, 1, 2, '2026-01-10', '2026-01-12', 2, 100000, 'confirmee')"))
    c.execute(sa.text("INSERT INTO paiements (id, reservation_id, montant, operateur, telephone, statut, reference) "
                      "VALUES (1, 1, 100000, 'wave', '0700000000', 'confirme', 'PCR-1')"))


def test_etat_a_cree_par_alembic_avec_donnees(base_jetable):
    url = base_jetable("etat_a")
    alembic_upgrade(url, "005_avis")
    eng = sa.create_engine(url)
    with eng.begin() as c:
        _donnees_etat_a(c)
    alembic_upgrade(url)
    assert ecarts(url) == []
    with eng.connect() as c:
        p = c.execute(sa.text("SELECT numero_telephone, reference_interne, montant_total, usager_id, statut FROM paiements")).one()
        assert tuple(p) == ("0700000000", "PCR-1", 100000.0, 2, "confirme")
        r = c.execute(sa.text("SELECT date_debut, prix_total FROM reservations")).one()
        assert str(r[0]) == "2026-01-10 00:00:00" and r[1] == 100000.0
        assert c.execute(sa.text("SELECT count(*) FROM users")).scalar() == 2
    eng.dispose()


def test_etat_b_cree_par_create_all_avec_donnees(base_jetable):
    url = base_jetable("etat_b")
    eng = sa.create_engine(url)
    with eng.begin() as c:
        c.exec_driver_sql(open(FIXTURE_B, encoding="utf-8").read())
        c.execute(sa.text("CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY)"))
        c.execute(sa.text("INSERT INTO alembic_version VALUES ('005_avis')"))
        c.execute(sa.text("INSERT INTO users (id, email, nom, prenom, hashed_password, role) VALUES (1,'a@x.ci','A','Aa','h','usager')"))
        c.execute(sa.text("INSERT INTO residences (id, proprietaire_id, titre, prix_par_nuit) VALUES (1, 1, 'Villa', 50000)"))
        c.execute(sa.text("INSERT INTO reservations (id, residence_id, usager_id, date_debut, date_fin, prix_total, statut, note, commentaire) "
                          "VALUES (1, 1, 1, '2026-01-10', '2026-01-12', 100000, 'terminee', 5, 'Parfait')"))
        c.execute(sa.text("INSERT INTO paiements (id, reservation_id, usager_id, montant, montant_total, operateur, "
                          "numero_telephone, reference_interne, statut) VALUES "
                          "(1, 1, 1, 100000, 102000, 'orange_money', '0700000000', 'PCR-2', 'initie')"))
    alembic_upgrade(url)
    assert ecarts(url) == []
    with eng.connect() as c:
        p = c.execute(sa.text("SELECT operateur, statut, montant_total FROM paiements")).one()
        assert tuple(p) == ("orange_money", "initie", 102000.0)
        # l'ancien avis (note sur la réservation) est copié dans la table avis, l'original reste
        assert tuple(c.execute(sa.text("SELECT note, texte, verifie FROM avis")).one()) == (5.0, "Parfait", True)
        assert c.execute(sa.text("SELECT note FROM reservations")).scalar() == 5
        assert tuple(c.execute(sa.text("SELECT nb_avis, note_moyenne FROM residences")).one()) == (1, 5.0)
    eng.dispose()


def test_migration_rejouable_sans_effet(base_jetable):
    """Relancer la migration 006 (après un stamp manuel en 005) ne casse rien."""
    url = base_jetable("rejeu")
    alembic_upgrade(url)
    eng = sa.create_engine(url)
    with eng.begin() as c:
        c.execute(sa.text("UPDATE alembic_version SET version_num='005_avis'"))
    alembic_upgrade(url)
    assert ecarts(url) == []
    eng.dispose()


def test_env_alembic_importe_tous_les_modeles():
    """Un modèle absent de alembic/env.py serait proposé à la suppression par --autogenerate."""
    import glob
    racine = os.path.dirname(os.path.dirname(__file__))
    env = open(os.path.join(racine, "alembic", "env.py"), encoding="utf-8").read()
    for f in glob.glob(os.path.join(racine, "models", "*.py")):
        nom = os.path.basename(f)[:-3]
        if nom != "__init__":
            assert nom in env, f"models/{nom}.py n'est pas importé dans alembic/env.py"


def test_etat_production_006_residences_updated_at(base_jetable):
    """État réel du VPS (décembre 2026) : migration « 006_residences_updated_at » appliquée hors dépôt,
    colonne residences.updated_at déjà créée (sans fuseau horaire). La mise à jour doit passer."""
    url = base_jetable("prod_006")
    alembic_upgrade(url, "005_avis")
    eng = sa.create_engine(url)
    with eng.begin() as c:
        _donnees_etat_a(c)
        c.execute(sa.text("ALTER TABLE residences ADD COLUMN updated_at TIMESTAMP WITHOUT TIME ZONE"))
        c.execute(sa.text("UPDATE residences SET updated_at = '2026-09-01 10:00:00'"))
        c.execute(sa.text("UPDATE alembic_version SET version_num = '006_residences_updated_at'"))
    alembic_upgrade(url)
    assert ecarts(url) == []
    with eng.connect() as c:
        assert c.execute(sa.text("SELECT version_num FROM alembic_version")).scalar() == "022_interventions_locataire"
        assert c.execute(sa.text("SELECT count(*) FROM residences WHERE updated_at IS NOT NULL")).scalar() == 1
        assert c.execute(sa.text("SELECT count(*) FROM users")).scalar() == 2
    eng.dispose()
