"""Routes of the Clip Settings step: saved settings and the still preview."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from app.api.schemas import (
    ClipSettingsModel,
    CurrentClipSettingsResponse,
    ErrorBody,
    ErrorResponse,
)
from app.api.source import RepositoryDep, SettingsDep
from app.application.clip_settings_use_cases import (
    GetClipSettings,
    GrabPreviewFrame,
    PreviewError,
    SaveClipSettings,
)
from app.application.moment_ports import MomentRepository
from app.application.preview_ports import ClipSettingsRepository, FrameGrabber, StreamResolver
from app.domain.clip_settings import OutputMode, SettingsError, SettingsErrorCode
from app.infrastructure.clip_settings_repository import SqliteClipSettingsRepository
from app.infrastructure.ffmpeg_frame import FfmpegFrameGrabber
from app.infrastructure.moment_repository import SqliteMomentRepository
from app.infrastructure.ytdlp_stream import YtDlpStreamResolver

router = APIRouter(prefix="/clip-settings", tags=["clip-settings"])
preview_router = APIRouter(prefix="/preview", tags=["preview"])

PREVIEW_ERROR_CODE = "preview_failed"


def settings_error_response(_: Request, error: Exception) -> JSONResponse:
    """Turn a `SettingsError` into a JSON answer with a stable code the frontend can translate."""
    assert isinstance(error, SettingsError)
    status = 409 if error.code is SettingsErrorCode.NO_SOURCE else 422
    body = ErrorResponse(error=ErrorBody(code=error.code.value, detail=error.detail))
    return JSONResponse(status_code=status, content=body.model_dump())


def preview_error_response(_: Request, error: Exception) -> JSONResponse:
    """Turn a `PreviewError` into a JSON answer (the preview is optional, so it is a 502)."""
    assert isinstance(error, PreviewError)
    body = ErrorResponse(error=ErrorBody(code=PREVIEW_ERROR_CODE, detail=error.detail))
    return JSONResponse(status_code=502, content=body.model_dump())


def get_settings_repository(settings: SettingsDep) -> ClipSettingsRepository:
    """Settings store; override in tests."""
    return SqliteClipSettingsRepository(settings.db_path)


_STREAM_RESOLVER = YtDlpStreamResolver()


def get_moment_repository(settings: SettingsDep) -> MomentRepository:
    """The search for moments; override in tests."""
    return SqliteMomentRepository(settings.db_path)


MomentRepoDep = Annotated[MomentRepository, Depends(get_moment_repository)]


def get_stream_resolver() -> StreamResolver:
    """Stream finder (yt-dlp), one shared instance so its address cache works; override in tests."""
    return _STREAM_RESOLVER


def get_frame_grabber() -> FrameGrabber:
    """Frame grabber (ffmpeg); override in tests."""
    return FfmpegFrameGrabber()


SettingsRepoDep = Annotated[ClipSettingsRepository, Depends(get_settings_repository)]


@router.get("", response_model=CurrentClipSettingsResponse)
def get_clip_settings(
    sources: RepositoryDep, settings: SettingsRepoDep
) -> CurrentClipSettingsResponse:
    """Return the saved settings of the current video so a reload shows them again."""
    saved = GetClipSettings(sources, settings).execute()
    return CurrentClipSettingsResponse(
        settings=ClipSettingsModel.from_domain(saved) if saved else None
    )


@router.put("", response_model=ClipSettingsModel)
def save_clip_settings(
    body: ClipSettingsModel,
    sources: RepositoryDep,
    settings: SettingsRepoDep,
    moments: MomentRepoDep,
) -> ClipSettingsModel:
    """Validate and save the settings."""
    saved = SaveClipSettings(sources, settings, moments).execute(body.to_domain())
    return ClipSettingsModel.from_domain(saved)


@preview_router.get("/frame")
def preview_frame(
    sources: RepositoryDep,
    resolver: Annotated[StreamResolver, Depends(get_stream_resolver)],
    grabber: Annotated[FrameGrabber, Depends(get_frame_grabber)],
    seconds: Annotated[float, Query(ge=0)] = 0,
    mode: OutputMode = OutputMode.FIT_BLUR,
    position: Annotated[int, Query(ge=0, le=100)] = 50,
) -> Response:
    """One 9:16 still of the video at `seconds` in the chosen output format.

    Only a single frame is read (the video is not downloaded). The work is blocking, so this is a
    plain `def`: FastAPI runs it in a worker thread.
    """
    image = GrabPreviewFrame(sources, resolver, grabber).execute(seconds, mode, position)
    return Response(
        content=image, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=60"}
    )
