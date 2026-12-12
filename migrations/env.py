from alembic import context

from platform_core.database import engine, metadata

with engine().connect() as connection:
    context.configure(connection=connection.execution_options(no_parameters=True), target_metadata=metadata)
    with context.begin_transaction(): context.run_migrations()
