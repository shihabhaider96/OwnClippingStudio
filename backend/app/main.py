"""FastAPI application factory and local server entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.api import clip_settings, health, jobs, source, style
from app.application.clip_settings_use_cases import PreviewError
from app.application.job_use_cases import ResumeJobs
from app.config import HOST, PORT, Settings, load_settings
from app.domain.clip_settings import SettingsError
from app.domain.clip_style import StyleError
from app.domain.job import JobError
from app.domain.source import SourceError
from app.infrastructure import database
from app.infrastructure.job_repository import SqliteJobRepository
from app.runtime import Runtime, build_runtime


def create_app(settings: Settings | None = None, runtime: Runtime | None = None) -> FastAPI:
    """Build the app; tests pass their own `settings` (temporary data folder) and `runtime`."""
    resolved = settings or load_settings()
    engine = runtime or build_runtime(resolved)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """Prepare folders and bring the database schema up to date before serving."""
        for folder in (resolved.temp_dir, resolved.cache_dir, resolved.models_dir):
            folder.mkdir(parents=True, exist_ok=True)
        connection = database.connect(resolved.db_path)
        try:
            database.migrate(connection)
        finally:
            connection.close()
        ResumeJobs(SqliteJobRepository(resolved.db_path), engine.worker, engine.folders).execute()
        engine.worker.start()
        yield
        engine.previews.stop()
        engine.worker.stop()

    app = FastAPI(title="OwnClipping Studio", lifespan=lifespan)
    app.state.settings = resolved
    app.state.runtime = engine
    app.add_exception_handler(SourceError, source.source_error_response)
    app.add_exception_handler(JobError, jobs.job_error_response)
    app.add_exception_handler(SettingsError, clip_settings.settings_error_response)
    app.add_exception_handler(PreviewError, clip_settings.preview_error_response)
    app.add_exception_handler(StyleError, style.style_error_response)
    app.include_router(health.router, prefix="/api")
    app.include_router(source.router, prefix="/api")
    app.include_router(source.update_router, prefix="/api")
    app.include_router(clip_settings.router, prefix="/api")
    app.include_router(clip_settings.preview_router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")
    app.include_router(jobs.settings_router, prefix="/api")
    app.include_router(jobs.storage_router, prefix="/api")
    app.include_router(style.router, prefix="/api")
    return app


app = create_app()


def run() -> None:
    """Start the server on 127.0.0.1 only; it must never be reachable from the network."""
    uvicorn.run("app.main:app", host=HOST, port=PORT)


if __name__ == "__main__":
    run()
