import os
from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context

config = context.config



if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Importer tous les modèles pour l'autogenerate
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from config import settings
from database import Base
# TOUS les modèles doivent être importés ici : un modèle oublié serait proposé
# à la suppression par `alembic revision --autogenerate`.
from models import user, residence, reservation, paiement, message, verification, securite, notification, devise, audit, idempotence, parametre  # noqa: F401
from modules.organisations import models as _m_org  # noqa: F401,E402
from modules.biens import models as _m_biens  # noqa: F401
from modules.crm import models as _m_crm  # noqa: F401,E402
from modules.transactions import models as _m_tx  # noqa: F401,E402
from modules.patrimoine import models as _m_pat  # noqa: F401,E402
from modules.sig import models as _m_sig  # noqa: F401,E402
from modules.facturation import models as _m_fact  # noqa: F401,E402
from modules.location import models as _m_loc  # noqa: F401,E402

config.set_main_option('sqlalchemy.url', settings.DATABASE_URL.replace('%', '%%'))

target_metadata = Base.metadata

# Ignorer les tables internes de PostGIS (spatial_ref_sys…) lors des comparaisons.
from geoalchemy2.alembic_helpers import include_object  # noqa: E402

def run_migrations_offline():
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"}, include_object=include_object)
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online():
    connectable = engine_from_config(config.get_section(config.config_ini_section), prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, include_object=include_object)
        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
