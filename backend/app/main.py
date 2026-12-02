"""FastAPI application factory and local server entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.api import health
from app.config import HOST, PORT, Settings, load_settings
from app.infrastructure import database


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app; tests pass their own `settings` to use a temporary data folder."""
    resolved = settings or load_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """Prepare folders and bring the database schema up to date before serving."""
        for folder in (resolved.temp_dir, resolved.output_dir, resolved.models_dir):
            folder.mkdir(parents=True, exist_ok=True)
        connection = database.connect(resolved.db_path)
        try:
            database.migrate(connection)
        finally:
            connection.close()
        yield

    app = FastAPI(title="OwnClipping Studio", lifespan=lifespan)
    app.include_router(health.router, prefix="/api")
    return app


app = create_app()


def run() -> None:
    """Start the server on 127.0.0.1 only; it must never be reachable from the network."""
    uvicorn.run("app.main:app", host=HOST, port=PORT)


if __name__ == "__main__":
    run()
