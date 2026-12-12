"""Routes of the processing engine: start a job, read it, cancel it, follow its progress."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from app.api.clip_settings import MomentRepoDep
from app.api.schemas import (
    AppSettingsChange,
    AppSettingsModel,
    CurrentJobResponse,
    ErrorBody,
    ErrorResponse,
    JobHistoryResponse,
    JobResponse,
    ProgressEventResponse,
    StartJobBody,
    StorageResponse,
)
from app.api.source import RepositoryDep, SettingsDep
from app.application.caption_ports import CaptionRepository
from app.application.job_ports import AppSettingsRepository, JobRepository
from app.application.job_use_cases import CancelJob, GetJob, StartJob, snapshot_event
from app.application.preview_ports import ClipSettingsRepository
from app.application.result_use_cases import (
    DeleteClip,
    OpenFolder,
    ReadStorage,
    RetryClips,
    clip_file,
    find_clip,
)
from app.application.style_ports import StyleRepository
from app.domain.job import JobError, JobErrorCode
from app.infrastructure.caption_repository import SqliteCaptionRepository
from app.infrastructure.clip_settings_repository import SqliteClipSettingsRepository
from app.infrastructure.job_repository import SqliteAppSettingsRepository, SqliteJobRepository
from app.infrastructure.style_repository import SqliteStyleRepository
from app.runtime import Runtime

router = APIRouter(prefix="/jobs", tags=["jobs"])
settings_router = APIRouter(prefix="/app-settings", tags=["app-settings"])
storage_router = APIRouter(prefix="/storage", tags=["storage"])

_STATUS_BY_CODE: dict[JobErrorCode, int] = {
    JobErrorCode.NO_SOURCE: 409,
    JobErrorCode.NO_SETTINGS: 409,
    JobErrorCode.JOB_RUNNING: 409,
    JobErrorCode.CAPTIONS_RUNNING: 409,
    JobErrorCode.NOT_ENOUGH_SPACE: 507,
    JobErrorCode.NOT_FOUND: 404,
    JobErrorCode.CLIP_NOT_FOUND: 404,
    JobErrorCode.CLIP_NOT_READY: 409,
    JobErrorCode.NOTHING_TO_RETRY: 409,
    JobErrorCode.BUSY: 409,
}
# The history on the Results screen shows this many of the newest jobs.
_HISTORY_LENGTH = 50
_KEEP_ALIVE_SECONDS = 15


def job_error_response(_: Request, error: Exception) -> JSONResponse:
    """Turn a `JobError` into a JSON answer with a stable code the frontend can translate."""
    assert isinstance(error, JobError)
    body = ErrorResponse(error=ErrorBody(code=error.code.value, detail=error.detail))
    return JSONResponse(status_code=_STATUS_BY_CODE[error.code], content=body.model_dump())


def get_runtime(request: Request) -> Runtime:
    """The processing engine the app was created with."""
    runtime: Runtime = request.app.state.runtime
    return runtime


RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


def get_job_repository(settings: SettingsDep) -> JobRepository:
    """Job store; override in tests."""
    return SqliteJobRepository(settings.db_path)


def get_app_settings_repository(settings: SettingsDep) -> AppSettingsRepository:
    """App settings store; override in tests."""
    return SqliteAppSettingsRepository(settings.db_path)


def get_clip_settings_repository(settings: SettingsDep) -> ClipSettingsRepository:
    """Clip settings store; override in tests."""
    return SqliteClipSettingsRepository(settings.db_path)


def get_style_repository(settings: SettingsDep) -> StyleRepository:
    """Style store; override in tests."""
    return SqliteStyleRepository(settings.db_path)


def get_caption_repository(settings: SettingsDep) -> CaptionRepository:
    """Caption store; override in tests."""
    return SqliteCaptionRepository(settings.db_path)


CaptionRepoDep = Annotated[CaptionRepository, Depends(get_caption_repository)]
JobsDep = Annotated[JobRepository, Depends(get_job_repository)]
StyleRepoDep = Annotated[StyleRepository, Depends(get_style_repository)]


@router.post("", response_model=JobResponse, status_code=201)
def start_job(
    sources: RepositoryDep,
    clip_settings: Annotated[ClipSettingsRepository, Depends(get_clip_settings_repository)],
    jobs: JobsDep,
    app_settings: Annotated[AppSettingsRepository, Depends(get_app_settings_repository)],
    runtime: RuntimeDep,
    styles: StyleRepoDep,
    captions: CaptionRepoDep,
    moments: MomentRepoDep,
    body: StartJobBody | None = None,
) -> JobResponse:
    """Start making the clips of the current video with the saved settings, style and captions."""
    # A preview still being made is no longer needed and would only make the clips wait.
    runtime.previews.cancel()
    job = StartJob(
        sources,
        clip_settings,
        jobs,
        app_settings,
        runtime.disk,
        runtime.folders,
        runtime.worker,
        styles,
        captions,
        runtime.captions,
        moments,
    ).execute(body.source_id if body else None)
    return JobResponse.from_domain(job, str(runtime.folders.output))


@router.get("", response_model=JobHistoryResponse)
def job_history(jobs: JobsDep, runtime: RuntimeDep) -> JobHistoryResponse:
    """The newest jobs first, so older clips can be opened again."""
    folder = str(runtime.folders.output)
    return JobHistoryResponse(
        jobs=[JobResponse.from_domain(job, folder) for job in jobs.recent(_HISTORY_LENGTH)]
    )


@router.get("/latest", response_model=CurrentJobResponse)
def latest_job(jobs: JobsDep, runtime: RuntimeDep) -> CurrentJobResponse:
    """The most recent job, so the Results screen can show it again after a reload."""
    job = GetJob(jobs).latest()
    return CurrentJobResponse(
        job=JobResponse.from_domain(job, str(runtime.folders.output)) if job else None
    )


@router.get("/{job_id}", response_model=JobResponse)
def read_job(job_id: str, jobs: JobsDep, runtime: RuntimeDep) -> JobResponse:
    """One job with its clips."""
    return JobResponse.from_domain(GetJob(jobs).by_id(job_id), str(runtime.folders.output))


@router.post("/{job_id}/cancel", response_model=JobResponse)
def cancel_job(job_id: str, jobs: JobsDep, runtime: RuntimeDep) -> JobResponse:
    """Stop the job: the running step is killed and its temporary files are deleted."""
    CancelJob(jobs, runtime.worker, runtime.broker).execute(job_id)
    return JobResponse.from_domain(GetJob(jobs).by_id(job_id), str(runtime.folders.output))


@router.post("/{job_id}/retry", response_model=JobResponse)
def retry_failed_clips(job_id: str, jobs: JobsDep, runtime: RuntimeDep) -> JobResponse:
    """Make every failed clip of the job again."""
    runtime.previews.cancel()
    job = RetryClips(jobs, runtime.worker, runtime.broker).execute(job_id)
    return JobResponse.from_domain(job, str(runtime.folders.output))


@router.post("/{job_id}/clips/{position}/retry", response_model=JobResponse)
def retry_clip(job_id: str, position: int, jobs: JobsDep, runtime: RuntimeDep) -> JobResponse:
    """Make one failed clip again."""
    runtime.previews.cancel()
    job = RetryClips(jobs, runtime.worker, runtime.broker).execute(job_id, position)
    return JobResponse.from_domain(job, str(runtime.folders.output))


@router.delete("/{job_id}/clips/{position}", response_model=JobResponse)
def delete_clip(job_id: str, position: int, jobs: JobsDep, runtime: RuntimeDep) -> JobResponse:
    """Delete a finished clip's file from the PC."""
    delete = DeleteClip(jobs, runtime.folders, runtime.thumbnails, runtime.shorts.forget)
    job = delete.execute(job_id, position)
    return JobResponse.from_domain(job, str(runtime.folders.output))


@router.get("/{job_id}/clips/{position}/file")
def read_clip_file(
    job_id: str, position: int, jobs: JobsDep, runtime: RuntimeDep, download: bool = False
) -> FileResponse:
    """Stream a finished clip (range requests work, so the player can seek).

    With `download=true` the browser saves it instead of playing it.
    """
    job = GetJob(jobs).by_id(job_id)
    path = clip_file(job, position, runtime.folders)
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=path.name,
        content_disposition_type="attachment" if download else "inline",
    )


@router.get("/{job_id}/clips/{position}/thumbnail")
def read_clip_thumbnail(job_id: str, position: int, jobs: JobsDep, runtime: RuntimeDep) -> Response:
    """A small picture of a finished clip; 404 when it cannot be made (card shows a placeholder)."""
    job = GetJob(jobs).by_id(job_id)
    path = clip_file(job, position, runtime.folders)
    clip = find_clip(job, position)
    picture = runtime.thumbnails.thumbnail(
        f"{job_id}_{clip.position}", path, float(clip.clip.end - clip.clip.start)
    )
    if picture is None:
        return Response(status_code=404)
    return FileResponse(picture, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


@router.post("/{job_id}/open-folder", status_code=204)
def open_folder(
    job_id: str, jobs: JobsDep, runtime: RuntimeDep, position: int | None = None
) -> None:
    """Show the output folder in Explorer; with `position` that clip is highlighted."""
    OpenFolder(jobs, runtime.folders, runtime.opener).execute(job_id, position)


@storage_router.get("", response_model=StorageResponse)
def read_storage(jobs: JobsDep, runtime: RuntimeDep) -> StorageResponse:
    """Free disk space and the size of the clips made today."""
    info = ReadStorage(jobs, runtime.folders, runtime.disk).execute()
    return StorageResponse(
        free_bytes=info.free_bytes,
        today_bytes=info.today_bytes,
        today_clips=info.today_clips,
        output_dir=str(runtime.folders.output),
    )


def _sse(event: ProgressEventResponse) -> str:
    """One Server-Sent Event."""
    return f"data: {event.model_dump_json()}\n\n"


@router.get("/{job_id}/events")
async def job_events(job_id: str, jobs: JobsDep, runtime: RuntimeDep) -> StreamingResponse:
    """Live progress as Server-Sent Events: the state now, then every update until the job ends."""
    GetJob(jobs).by_id(job_id)
    subscription = runtime.broker.subscribe(job_id)

    async def stream() -> AsyncIterator[str]:
        """Send the snapshot first, then the live events; a heartbeat keeps the connection open."""
        try:
            first = snapshot_event(GetJob(jobs).by_id(job_id))
            yield _sse(ProgressEventResponse.from_domain(first))
            if not first.status.is_active:
                return
            while True:
                try:
                    event = await asyncio.wait_for(subscription.queue.get(), _KEEP_ALIVE_SECONDS)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield _sse(ProgressEventResponse.from_domain(event))
                if not event.status.is_active:
                    return
        finally:
            subscription.close()

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@settings_router.get("", response_model=AppSettingsModel)
def read_app_settings(
    repository: Annotated[AppSettingsRepository, Depends(get_app_settings_repository)],
) -> AppSettingsModel:
    """The settings of the whole app."""
    return _app_settings(repository)


@settings_router.put("", response_model=AppSettingsModel)
def write_app_settings(
    body: AppSettingsChange,
    repository: Annotated[AppSettingsRepository, Depends(get_app_settings_repository)],
) -> AppSettingsModel:
    """Change the settings of the whole app."""
    if body.keep_downloads is not None:
        repository.set_keep_downloads(body.keep_downloads)
    if body.my_language is not None:
        repository.set_my_language(body.my_language)
    if body.hide_bad_words is not None:
        repository.set_hide_bad_words(body.hide_bad_words)
    return _app_settings(repository)


def _app_settings(repository: AppSettingsRepository) -> AppSettingsModel:
    """All settings of the whole app as they are stored."""
    return AppSettingsModel(
        keep_downloads=repository.keep_downloads(),
        my_language=repository.my_language(),
        hide_bad_words=repository.hide_bad_words(),
    )
