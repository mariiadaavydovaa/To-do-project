import asyncio
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app.api import auth, categories, tasks
from app.database import make_database, migrate


def create_app(database_path: Path | None = None) -> FastAPI:
    path = (
        database_path or Path(os.getenv("DATABASE_PATH", "data/todo.db"))
    ).resolve()
    engine, session_factory = make_database(path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Apply migrations automatically before accepting requests.
        await asyncio.to_thread(migrate, path)
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title="To-Do API", version="1.0", lifespan=lifespan)
    app.state.session_factory = session_factory
    app.state.secret = os.getenv("JWT_SECRET") or secrets.token_urlsafe(48)
    app.include_router(auth.router)
    app.include_router(categories.router)
    app.include_router(tasks.router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
