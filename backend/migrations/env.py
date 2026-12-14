from alembic import context
from sqlalchemy import create_engine

import ebbflow.models  # noqa: F401  (registers models on Base.metadata)
from ebbflow.config import get_settings
from ebbflow.models.base import Base

config = context.config
target_metadata = Base.metadata
# An explicit sqlalchemy.url (set by the test harness) wins over the app settings.
url = config.get_main_option("sqlalchemy.url") or get_settings().database_url

if context.is_offline_mode():
    context.configure(url=url, literal_binds=True, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
