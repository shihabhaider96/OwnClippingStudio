"""Routes of the Style step: the saved style and its preview video."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from app.api.clip_settings import MomentRepoDep, SettingsRepoDep
from app.api.jobs import CaptionRepoDep, RuntimeDep, StyleRepoDep, get_app_settings_repository
from app.api.schemas import (
    CurrentStyleResponse,
    ErrorBody,
    ErrorResponse,
    PreviewBody,
    PreviewResponse,
    StyleModel,
)
from app.api.source import RepositoryDep
from app.application.job_ports import AppSettingsRepository
from app.application.style_preview import StylePreviewService
from app.application.style_use_cases import GetStyle, SaveStyle, StartStylePreview
from app.domain.clip_style import StyleError, StyleErrorCode

router = APIRouter(prefix="/style", tags=["style"])

_STATUS_BY_CODE: dict[StyleErrorCode, int] = {
    StyleErrorCode.NO_SOURCE: 409,
    StyleErrorCode.NO_SETTINGS: 409,
    StyleErrorCode.TEXT_TOO_LONG: 422,
    StyleErrorCode.NOTHING_TO_PREVIEW: 422,
    StyleErrorCode.PREVIEW_NOT_FOUND: 404,
}
_POLL_SECONDS = 0.2
_KEEP_ALIVE_SECONDS = 15


def style_error_response(_: Request, error: Exception) -> JSONResponse:
    """Turn a `StyleError` into a JSON answer with a stable code the frontend can translate."""
    assert isinstance(error, StyleError)
    body = ErrorResponse(error=ErrorBody(code=error.code.value, detail=error.detail))
    return JSONResponse(status_code=_STATUS_BY_CODE[error.code], content=body.model_dump())


def get_preview_service(runtime: RuntimeDep) -> StylePreviewService:
    """The preview renderer the app was created with."""
    return runtime.previews


PreviewsDep = Annotated[StylePreviewService, Depends(get_preview_service)]


@router.get("", response_model=CurrentStyleResponse)
def get_style(sources: RepositoryDep, styles: StyleRepoDep) -> CurrentStyleResponse:
    """The saved style of the current video so a reload shows it again."""
    saved = GetStyle(sources, styles).execute()
    return CurrentStyleResponse(style=StyleModel.from_domain(*saved) if saved else None)


@router.put("", response_model=StyleModel)
def save_style(body: StyleModel, sources: RepositoryDep, styles: StyleRepoDep) -> StyleModel:
    """Validate and save the style."""
    saved = SaveStyle(sources, styles).execute(body.source_id, body.to_domain())
    return StyleModel.from_domain(body.source_id, saved)


@router.post("/preview", response_model=PreviewResponse, status_code=202)
def start_preview(
    body: PreviewBody,
    sources: RepositoryDep,
    clip_settings: SettingsRepoDep,
    previews: PreviewsDep,
    captions: CaptionRepoDep,
    moments: MomentRepoDep,
    app_settings: Annotated[AppSettingsRepository, Depends(get_app_settings_repository)],
) -> PreviewResponse:
    """Render a preview in the background; an earlier preview still being made is cancelled."""
    state = StartStylePreview(
        sources, clip_settings, previews, captions, moments, app_settings
    ).execute(body.style.to_domain(), body.part, body.sample_text)
    return PreviewResponse.from_domain(state)


@router.delete("/preview", status_code=204)
def cancel_preview(previews: PreviewsDep) -> None:
    """Stop the preview being made."""
    previews.cancel()


@router.get("/preview/{preview_id}/events")
async def preview_events(preview_id: str, previews: PreviewsDep) -> StreamingResponse:
    """The preview's state as Server-Sent Events: now, then every change until it ends."""
    previews.state(preview_id)

    async def stream() -> AsyncIterator[str]:
        """Send each new state; a heartbeat keeps the connection open."""
        last = None
        quiet = 0.0
        while True:
            try:
                state = previews.state(preview_id)
            except StyleError:
                return
            if state != last:
                last, quiet = state, 0.0
                yield f"data: {PreviewResponse.from_domain(state).model_dump_json()}\n\n"
                if state.status.is_final:
                    return
            elif quiet >= _KEEP_ALIVE_SECONDS:
                quiet = 0.0
                yield ": keep-alive\n\n"
            await asyncio.sleep(_POLL_SECONDS)
            quiet += _POLL_SECONDS

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@router.get("/preview/{preview_id}/file")
def preview_file(preview_id: str, previews: PreviewsDep) -> FileResponse:
    """The finished preview video (range requests work)."""
    return FileResponse(previews.file(preview_id), media_type="video/mp4")
