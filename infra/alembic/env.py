import os

from alembic import context
from curious_relay.models import application, identity  # noqa: F401
from curious_relay.models.base import Base
from sqlalchemy import create_engine, pool

target_metadata = Base.metadata


def include_object(object, name, type_, reflected, compare_to):
    # Procrastinate owns its schema/migrations. Application autogenerate must never drop its tables.
    return not (type_ == "table" and reflected and name.startswith("procrastinate_"))


url = os.environ["RELAY_DATABASE_URL"]
if url.startswith("postgresql://"):
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)

if context.is_offline_mode():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()
