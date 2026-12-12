"""Routes of "Find moments": search a video, follow the search, pick and adjust moments."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.clip_settings import SettingsRepoDep
from app.api.jobs import RuntimeDep, StyleRepoDep, get_app_settings_repository
from app.api.moment_schemas import (
    FindMomentsBody,
    MomentEditBody,
    MomentsResponse,
    SelectMomentsBody,
    SentencesResponse,
    ShowMoreBody,
)
from app.api.schemas import ErrorBody, ErrorResponse
from app.api.source import RepositoryDep
from app.application.job_ports import AppSettingsRepository
from app.application.moment_use_cases import MomentActions
from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.clip_style import ClipStyle
from app.domain.moment_job import MomentError, MomentErrorCode

router = APIRouter(prefix="/moments", tags=["moments"])

_STATUS_BY_CODE: dict[MomentErrorCode, int] = {
    MomentErrorCode.NO_SOURCE: 409,
    MomentErrorCode.RUNNING: 409,
    MomentErrorCode.NOT_FOUND: 404,
    MomentErrorCode.CONSENT_NEEDED: 409,
    MomentErrorCode.NOT_ENOUGH_SPACE: 507,
    MomentErrorCode.BAD_RANGE: 400,
}
# Progress is sent at most twice a second.
_POLL_SECONDS = 0.5
_KEEP_ALIVE_SECONDS = 15


def moment_error_response(_: Request, error: Exception) -> JSONResponse:
    """Turn a `MomentError` into a JSON answer with a stable code the frontend can translate."""
    assert isinstance(error, MomentError)
    body = ErrorResponse(error=ErrorBody(code=error.code.value, detail=error.detail))
    return JSONResponse(status_code=_STATUS_BY_CODE[error.code], content=body.model_dump())


def get_moment_actions(
    sources: RepositoryDep,
    styles: StyleRepoDep,
    clip_settings: SettingsRepoDep,
    runtime: RuntimeDep,
    app_settings: Annotated[AppSettingsRepository, Depends(get_app_settings_repository)],
) -> MomentActions:
    """The use cases around the app's search, folders and stores."""

    def defaults(source_id: str) -> tuple[CaptionLanguage, CaptionQuality]:
        """A video starts with its captions' choices, or "My videos are usually in"."""
        saved = styles.current(source_id)
        if saved is None:
            return CaptionLanguage(app_settings.my_language()), ClipStyle().captions.quality
        return saved.captions.language, saved.captions.quality

    return MomentActions(
        sources, runtime.moments, runtime.folders, runtime.disk, runtime.previews, defaults
    )


ActionsDep = Annotated[MomentActions, Depends(get_moment_actions)]


@router.get("", response_model=MomentsResponse)
def read_moments(
    actions: ActionsDep,
    language: CaptionLanguage | None = None,
    quality: CaptionQuality | None = None,
) -> MomentsResponse:
    """The moments of the current video; the estimate is for the choices asked about."""
    return MomentsResponse.from_domain(actions.read(language, quality))


@router.post("/find", response_model=MomentsResponse, status_code=202)
def find_moments(body: FindMomentsBody, actions: ActionsDep) -> MomentsResponse:
    """Search the current video in the background."""
    view = actions.find(
        body.language, body.quality, allow_download=body.allow_download, fresh=body.fresh
    )
    return MomentsResponse.from_domain(view)


@router.post("/cancel", response_model=MomentsResponse)
def cancel_search(actions: ActionsDep) -> MomentsResponse:
    """Stop the search; what was transcribed is kept for the next try."""
    return MomentsResponse.from_domain(actions.cancel())


@router.put("/show-more", response_model=MomentsResponse)
def show_more_moments(body: ShowMoreBody, actions: ActionsDep) -> MomentsResponse:
    """Lower the score limit of the list, or put it back."""
    return MomentsResponse.from_domain(actions.show_more(body.enabled))


@router.post("/select", response_model=MomentsResponse)
def select_moments(body: SelectMomentsBody, actions: ActionsDep) -> MomentsResponse:
    """Tick or untick moments."""
    return MomentsResponse.from_domain(actions.select(body.ids, body.selected))


@router.patch("/{moment_id}", response_model=MomentsResponse)
def edit_moment(moment_id: str, body: MomentEditBody, actions: ActionsDep) -> MomentsResponse:
    """Tick, move or rename the hook of one moment."""
    if body.first is not None or body.last is not None or body.hook is not None:
        actions.adjust(moment_id, body.first, body.last, body.hook)
    if body.selected is not None:
        actions.select([moment_id], body.selected)
    return MomentsResponse.from_domain(actions.read())


@router.get("/sentences", response_model=SentencesResponse)
def read_sentences(actions: ActionsDep) -> SentencesResponse:
    """The sentences of the searched video."""
    return SentencesResponse.from_domain(actions.sentences())


@router.get("/events")
async def moment_events(actions: ActionsDep) -> StreamingResponse:
    """The search as Server-Sent Events: now, then every change until it ends."""

    async def stream() -> AsyncIterator[str]:
        """Send each new state; a heartbeat keeps the connection open."""
        last = None
        quiet = 0.0
        while True:
            body = MomentsResponse.from_domain(await asyncio.to_thread(actions.read))
            # Free card memory changes while the model loads; it is no news about the search.
            state = body.model_dump_json(exclude={"on_card", "estimate_seconds", "downloads"})
            if state != last:
                last, quiet = state, 0.0
                yield f"data: {body.model_dump_json()}\n\n"
                if body.status not in ("queued", "running"):
                    return
            elif quiet >= _KEEP_ALIVE_SECONDS:
                quiet = 0.0
                yield ": keep-alive\n\n"
            await asyncio.sleep(_POLL_SECONDS)
            quiet += _POLL_SECONDS

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )
