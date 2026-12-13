from alembic import context
from sqlalchemy import create_engine

from ebbflow.config import get_settings

config = context.config
# An explicit sqlalchemy.url (set by the test harness) wins over the app settings.
url = config.get_main_option("sqlalchemy.url") or get_settings().database_url

if context.is_offline_mode():
    context.configure(url=url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
