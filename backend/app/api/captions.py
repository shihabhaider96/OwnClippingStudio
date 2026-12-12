"""Routes of the captions: read, write them (speech to text), type and edit them."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.clip_settings import SettingsRepoDep
from app.api.jobs import CaptionRepoDep, RuntimeDep, StyleRepoDep, get_app_settings_repository
from app.api.schemas import (
    CaptionEditBody,
    CaptionsResponse,
    ErrorBody,
    ErrorResponse,
    UncensorBody,
)
from app.api.source import RepositoryDep
from app.application.caption_use_cases import CaptionActions
from app.application.job_ports import AppSettingsRepository
from app.application.moment_use_cases import SavedWords
from app.domain.caption_job import CaptionError, CaptionErrorCode

router = APIRouter(prefix="/captions", tags=["captions"])

_STATUS_BY_CODE: dict[CaptionErrorCode, int] = {
    CaptionErrorCode.NO_SOURCE: 409,
    CaptionErrorCode.NO_SETTINGS: 409,
    CaptionErrorCode.JOB_RUNNING: 409,
    CaptionErrorCode.OUTDATED: 409,
    CaptionErrorCode.CLIP_NOT_FOUND: 404,
}
# Progress is sent at most twice a second.
_POLL_SECONDS = 0.5
_KEEP_ALIVE_SECONDS = 15


def caption_error_response(_: Request, error: Exception) -> JSONResponse:
    """Turn a `CaptionError` into a JSON answer with a stable code the frontend can translate."""
    assert isinstance(error, CaptionError)
    body = ErrorResponse(error=ErrorBody(code=error.code.value, detail=error.detail))
    return JSONResponse(status_code=_STATUS_BY_CODE[error.code], content=body.model_dump())


def get_caption_actions(
    sources: RepositoryDep,
    clip_settings: SettingsRepoDep,
    styles: StyleRepoDep,
    captions: CaptionRepoDep,
    runtime: RuntimeDep,
    app_settings: Annotated[AppSettingsRepository, Depends(get_app_settings_repository)],
) -> CaptionActions:
    """The caption use cases around the app's stores and caption job."""
    words = SavedWords(runtime.moments.tools.transcripts)
    return CaptionActions(
        sources, clip_settings, styles, captions, runtime.captions, words, app_settings
    )


ActionsDep = Annotated[CaptionActions, Depends(get_caption_actions)]


@router.get("", response_model=CaptionsResponse)
def read_captions(actions: ActionsDep) -> CaptionsResponse:
    """The captions of the current video and the state of the job writing them."""
    return CaptionsResponse.from_domain(actions.read())


@router.post("/generate", response_model=CaptionsResponse, status_code=202)
def generate_captions(actions: ActionsDep) -> CaptionsResponse:
    """Write captions for the current clips in the background; earlier lines are replaced."""
    return CaptionsResponse.from_domain(actions.generate())


@router.post("/cancel", response_model=CaptionsResponse)
def cancel_captions(actions: ActionsDep) -> CaptionsResponse:
    """Stop writing; clips that are finished keep their lines."""
    return CaptionsResponse.from_domain(actions.cancel())


@router.post("/own", response_model=CaptionsResponse)
def own_captions(actions: ActionsDep) -> CaptionsResponse:
    """Start (or keep) a set of captions the person types."""
    return CaptionsResponse.from_domain(actions.start_own())


@router.post("/clips/{number}/lines", response_model=CaptionsResponse)
def edit_line(number: int, body: CaptionEditBody, actions: ActionsDep) -> CaptionsResponse:
    """Change, add or delete one line of a clip."""
    return CaptionsResponse.from_domain(actions.edit(number, body.index, body.text, body.start_ms))


@router.post("/clips/{number}/uncensor", response_model=CaptionsResponse)
def uncensor_word(number: int, body: UncensorBody, actions: ActionsDep) -> CaptionsResponse:
    """Show an offensive word in one clip, or mask it again."""
    return CaptionsResponse.from_domain(actions.uncensor(number, body.word, body.show))


@router.get("/events")
async def caption_events(actions: ActionsDep) -> StreamingResponse:
    """The captions as Server-Sent Events: now, then every change until the job ends."""

    async def stream() -> AsyncIterator[str]:
        """Send each new state; a heartbeat keeps the connection open."""
        last = None
        quiet = 0.0
        while True:
            view = actions.read()
            if view != last:
                last, quiet = view, 0.0
                yield f"data: {CaptionsResponse.from_domain(view).model_dump_json()}\n\n"
                if not view.status.is_active:
                    return
            elif quiet >= _KEEP_ALIVE_SECONDS:
                quiet = 0.0
                yield ": keep-alive\n\n"
            await asyncio.sleep(_POLL_SECONDS)
            quiet += _POLL_SECONDS

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )
