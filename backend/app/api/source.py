"""Routes of the Source step."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Protocol

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from app.api.schemas import (
    CurrentSourceResponse,
    ErrorBody,
    ErrorResponse,
    FileRequest,
    LinkRequest,
    SourceResponse,
    UpdateYtDlpResponse,
)
from app.application.job_ports import ThumbnailMaker
from app.application.source_ports import (
    MediaProbe,
    MetadataReader,
    SourceRepository,
    YtDlpUpdater,
)
from app.application.source_use_cases import (
    ClearSource,
    GetCurrentSource,
    ReadLinkMetadata,
    RegisterLocalFile,
    UpdateYtDlp,
)
from app.config import Settings
from app.domain.source import SourceError, SourceErrorCode, SourceKind
from app.infrastructure.file_picker import TkFilePicker
from app.infrastructure.media_probe import FfprobeMediaProbe
from app.infrastructure.source_repository import SqliteSourceRepository
from app.infrastructure.ytdlp_reader import YtDlpMetadataReader
from app.infrastructure.ytdlp_update import PipYtDlpUpdater

router = APIRouter(
    prefix="/source",
    tags=["source"],
    responses={status: {"model": ErrorResponse} for status in (403, 404, 422, 502, 503)},
)

_STATUS_BY_CODE: dict[SourceErrorCode, int] = {
    SourceErrorCode.INVALID_LINK: 422,
    SourceErrorCode.UNAVAILABLE: 404,
    SourceErrorCode.LOGIN_REQUIRED: 403,
    SourceErrorCode.UNSUPPORTED_SITE: 422,
    SourceErrorCode.NOT_STARTED: 409,
    SourceErrorCode.NO_INTERNET: 503,
    SourceErrorCode.YTDLP_OUTDATED: 502,
    SourceErrorCode.FILE_NOT_FOUND: 404,
    SourceErrorCode.NOT_A_VIDEO: 422,
    SourceErrorCode.UPDATE_FAILED: 500,
    SourceErrorCode.UNKNOWN: 502,
}


class FilePicker(Protocol):
    """Shows a file dialog (a port, so tests can answer without opening a window)."""

    def pick(self) -> str | None:
        """Return the chosen path or `None` when cancelled."""


def source_error_response(_: Request, error: Exception) -> JSONResponse:
    """Turn a `SourceError` into a JSON answer with a stable code the frontend can translate."""
    assert isinstance(error, SourceError)
    body = ErrorResponse(error=ErrorBody(code=error.code.value, detail=error.detail))
    return JSONResponse(status_code=_STATUS_BY_CODE[error.code], content=body.model_dump())


def get_settings(request: Request) -> Settings:
    """The settings the app was created with."""
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_repository(settings: SettingsDep) -> SourceRepository:
    """Session store; override in tests."""
    return SqliteSourceRepository(settings.db_path)


def get_metadata_reader() -> MetadataReader:
    """Metadata reader (yt-dlp); override in tests."""
    return YtDlpMetadataReader()


def get_media_probe() -> MediaProbe:
    """File probe (ffprobe); override in tests."""
    return FfprobeMediaProbe()


def get_file_picker() -> FilePicker:
    """Native file dialog; override in tests."""
    return TkFilePicker()


def get_updater() -> YtDlpUpdater:
    """yt-dlp updater (pip); override in tests."""
    return PipYtDlpUpdater()


def get_thumbnails(request: Request) -> ThumbnailMaker:
    """Makes the local file's picture; override in tests."""
    thumbnails: ThumbnailMaker = request.app.state.runtime.thumbnails
    return thumbnails


RepositoryDep = Annotated[SourceRepository, Depends(get_repository)]

# The picture of a local file is taken this far into the video (skips a black first frame).
_FILE_THUMBNAIL_FRACTION = 0.10


# The endpoints below are plain `def`, so FastAPI runs their blocking work (network, ffprobe,
# a modal file dialog) in a worker thread and the event loop stays free.


@router.get("", response_model=CurrentSourceResponse)
def get_current_source(repository: RepositoryDep) -> CurrentSourceResponse:
    """Return the source kept by the session so a reload shows it again."""
    source = GetCurrentSource(repository).execute()
    return CurrentSourceResponse(source=SourceResponse.from_domain(source) if source else None)


@router.delete("", status_code=204)
def clear_source(repository: RepositoryDep) -> Response:
    """Forget the current source."""
    ClearSource(repository).execute()
    return Response(status_code=204)


@router.post("/link", response_model=SourceResponse)
def read_link(
    body: LinkRequest,
    repository: RepositoryDep,
    reader: Annotated[MetadataReader, Depends(get_metadata_reader)],
) -> SourceResponse:
    """Read a link's metadata with yt-dlp (nothing is downloaded) and make it the source."""
    return SourceResponse.from_domain(ReadLinkMetadata(reader, repository).execute(body.url))


@router.post("/file", response_model=SourceResponse)
def register_file(
    body: FileRequest,
    repository: RepositoryDep,
    probe: Annotated[MediaProbe, Depends(get_media_probe)],
) -> SourceResponse:
    """Use a video file by its path on this PC (the file is not copied)."""
    return SourceResponse.from_domain(RegisterLocalFile(probe, repository).execute(body.path))


@router.post("/file/pick", response_model=CurrentSourceResponse)
def pick_file(
    repository: RepositoryDep,
    probe: Annotated[MediaProbe, Depends(get_media_probe)],
    picker: Annotated[FilePicker, Depends(get_file_picker)],
) -> CurrentSourceResponse:
    """Open the file dialog on this PC; `source` is `null` when the person cancels it."""
    path = picker.pick()
    if path is None:
        return CurrentSourceResponse(source=None)
    source = RegisterLocalFile(probe, repository).execute(path)
    return CurrentSourceResponse(source=SourceResponse.from_domain(source))


@router.get("/file", response_class=FileResponse)
def stream_file(repository: RepositoryDep) -> FileResponse:
    """Serve the chosen local video to the preview player (supports range requests).

    Only the registered source file is ever served, never a path chosen by the caller.
    """
    source = repository.current()
    if source is None or source.kind is not SourceKind.FILE or not source.file_path:
        raise SourceError(SourceErrorCode.FILE_NOT_FOUND, "No local file is selected.")
    if not Path(source.file_path).is_file():
        raise SourceError(SourceErrorCode.FILE_NOT_FOUND, source.file_path)
    return FileResponse(source.file_path)


@router.get("/file/thumbnail")
def file_thumbnail(
    repository: RepositoryDep,
    thumbnails: Annotated[ThumbnailMaker, Depends(get_thumbnails)],
) -> Response:
    """One picture of the chosen local video (one FFmpeg frame, about 10% in, then remembered).

    404 when there is no local source or no picture can be made; the card shows a placeholder.
    """
    source = repository.current()
    if source is None or source.kind is not SourceKind.FILE or not source.file_path:
        return Response(status_code=404)
    path = Path(source.file_path)
    if not path.is_file():
        return Response(status_code=404)
    picture = thumbnails.thumbnail(
        f"source_{source.id}", path, source.duration_seconds or 0.0, _FILE_THUMBNAIL_FRACTION
    )
    if picture is None:
        return Response(status_code=404)
    return FileResponse(picture, media_type="image/jpeg")


update_router = APIRouter(prefix="/tools", tags=["tools"])


@update_router.post("/yt-dlp/update", response_model=UpdateYtDlpResponse)
def update_yt_dlp(
    updater: Annotated[YtDlpUpdater, Depends(get_updater)],
) -> UpdateYtDlpResponse:
    """Update yt-dlp (the usual fix when a site changed) and report the new version."""
    return UpdateYtDlpResponse(version=UpdateYtDlp(updater).execute())
