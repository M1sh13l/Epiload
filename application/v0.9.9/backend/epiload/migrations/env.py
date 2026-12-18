from alembic import context
from epiload.db import engine
from epiload.tables import Base

target_metadata = Base.metadata


def run():
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=conn.dialect.name == "sqlite",
                          compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


run()
