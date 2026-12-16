import os
from pathlib import Path

from alembic import context
from sqlalchemy import URL, create_engine

from app.models import Base

# Alembic uses synchronous SQLite only during migrations.
path = Path(
    context.config.attributes.get(
        "database_path", os.getenv("DATABASE_PATH", "data/todo.db")
    )
).resolve()
path.parent.mkdir(parents=True, exist_ok=True)
url = URL.create("sqlite", database=str(path))

if context.is_offline_mode():
    context.configure(
        url=url.render_as_string(hide_password=False),
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
