"""FastAPI application factory and local server entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.api import clip_settings, health, source
from app.application.clip_settings_use_cases import PreviewError
from app.config import HOST, PORT, Settings, load_settings
from app.domain.clip_settings import SettingsError
from app.domain.source import SourceError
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
    app.state.settings = resolved
    app.add_exception_handler(SourceError, source.source_error_response)
    app.add_exception_handler(SettingsError, clip_settings.settings_error_response)
    app.add_exception_handler(PreviewError, clip_settings.preview_error_response)
    app.include_router(health.router, prefix="/api")
    app.include_router(source.router, prefix="/api")
    app.include_router(source.update_router, prefix="/api")
    app.include_router(clip_settings.router, prefix="/api")
    app.include_router(clip_settings.preview_router, prefix="/api")
    return app


app = create_app()


def run() -> None:
    """Start the server on 127.0.0.1 only; it must never be reachable from the network."""
    uvicorn.run("app.main:app", host=HOST, port=PORT)


if __name__ == "__main__":
    run()
