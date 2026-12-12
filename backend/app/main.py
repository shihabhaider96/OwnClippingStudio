"""FastAPI application factory and local server entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.api import (
    captions,
    clip_settings,
    health,
    jobs,
    maintenance,
    moments,
    source,
    storage,
    style,
    thumbnails,
)
from app.application.clip_settings_use_cases import PreviewError
from app.application.job_use_cases import ResumeJobs
from app.application.maintenance import RemoveStaleFiles
from app.config import HOST, Settings, load_settings, server_port
from app.domain.caption_job import CaptionError
from app.domain.clip_settings import SettingsError
from app.domain.clip_style import StyleError
from app.domain.job import JobError
from app.domain.moment_job import MomentError
from app.domain.source import SourceError
from app.domain.storage import StorageError
from app.domain.thumbnail import ThumbnailError
from app.infrastructure import database
from app.infrastructure.job_repository import SqliteJobRepository
from app.infrastructure.process_group import end_children_with_this_process
from app.infrastructure.source_repository import SqliteSourceRepository
from app.runtime import Runtime, build_runtime

_SHUTDOWN_GRACE_SECONDS = 2


def create_app(settings: Settings | None = None, runtime: Runtime | None = None) -> FastAPI:
    """Build the app; tests pass their own `settings` (temporary data folder) and `runtime`."""
    resolved = settings or load_settings()
    engine = runtime or build_runtime(resolved)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """Bring the database up to date and choose the folders before serving."""
        resolved.data_dir.mkdir(parents=True, exist_ok=True)
        connection = database.connect(resolved.db_path)
        try:
            database.migrate(connection)
        finally:
            connection.close()
        engine.storage.apply_saved()
        engine.folders.create()
        job_store = SqliteJobRepository(resolved.db_path)
        ResumeJobs(job_store, engine.worker, engine.folders).execute()
        sources = SqliteSourceRepository(resolved.db_path)
        RemoveStaleFiles(job_store, sources, engine.folders).execute()
        # After the clean-up, and before anything that would read the files being moved.
        engine.storage.move_pending()
        engine.graphics.start()
        engine.worker.start()
        # After the clean-up of `ResumeJobs`, which empties the temp folder.
        engine.captions.resume()
        engine.moments.resume()
        yield
        # The worker first: a job waiting behind a preview must not start while closing.
        engine.worker.stop()
        engine.captions.stop()
        engine.moments.stop()
        engine.shorts.stop()
        engine.previews.stop()
        engine.storage.stop()

    app = FastAPI(title="OwnClipping Studio", lifespan=lifespan)
    app.state.settings = resolved
    app.state.runtime = engine
    app.add_exception_handler(SourceError, source.source_error_response)
    app.add_exception_handler(JobError, jobs.job_error_response)
    app.add_exception_handler(SettingsError, clip_settings.settings_error_response)
    app.add_exception_handler(PreviewError, clip_settings.preview_error_response)
    app.add_exception_handler(StyleError, style.style_error_response)
    app.add_exception_handler(CaptionError, captions.caption_error_response)
    app.add_exception_handler(StorageError, storage.storage_error_response)
    app.add_exception_handler(MomentError, moments.moment_error_response)
    app.add_exception_handler(ThumbnailError, thumbnails.thumbnail_error_response)
    app.include_router(health.router, prefix="/api")
    app.include_router(source.router, prefix="/api")
    app.include_router(maintenance.router, prefix="/api")
    app.include_router(clip_settings.router, prefix="/api")
    app.include_router(clip_settings.preview_router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")
    app.include_router(jobs.settings_router, prefix="/api")
    app.include_router(jobs.storage_router, prefix="/api")
    app.include_router(style.router, prefix="/api")
    app.include_router(captions.router, prefix="/api")
    app.include_router(storage.router, prefix="/api")
    app.include_router(moments.router, prefix="/api")
    app.include_router(thumbnails.router, prefix="/api")
    return app


app = create_app()


def run() -> None:
    """Start the server on 127.0.0.1 only; it must never be reachable from the network."""
    # An open progress stream must not keep the server alive until the job is finished: after a
    # short grace period it is closed, and the shutdown above interrupts the job.
    end_children_with_this_process()
    uvicorn.run(
        "app.main:app",
        host=HOST,
        port=server_port(),
        timeout_graceful_shutdown=_SHUTDOWN_GRACE_SECONDS,
    )


if __name__ == "__main__":
    run()
