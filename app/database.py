from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import Request
from sqlalchemy import URL, event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

ROOT = Path(__file__).resolve().parents[1]


def make_database(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_async_engine(
        URL.create("sqlite+aiosqlite", database=str(path))
    )

    @event.listens_for(engine.sync_engine, "connect")
    def enable_foreign_keys(connection, _):
        # SQLite does not enforce foreign keys by default.
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine, async_sessionmaker(engine, expire_on_commit=False)


def migrate(path: Path):
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.attributes["database_path"] = path
    command.upgrade(config, "head")


async def get_db(request: Request):
    async with request.app.state.session_factory() as session:
        yield session
