"""Routes of the Shorts thumbnails: read, make, change and fetch them."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.api.jobs import RuntimeDep
from app.api.schemas import ErrorBody, ErrorResponse
from app.application.thumbnail_service import ThumbnailStatus, ThumbnailView
from app.domain.thumbnail import (
    MAX_TEXT_LENGTH,
    Design,
    ThumbnailError,
    ThumbnailErrorCode,
    ThumbnailTemplate,
)

router = APIRouter(prefix="/jobs", tags=["shorts-thumbnails"])

_STATUS_BY_CODE: dict[ThumbnailErrorCode, int] = {
    ThumbnailErrorCode.NOT_MADE: 404,
    ThumbnailErrorCode.FRAMES_FAILED: 500,
    ThumbnailErrorCode.RENDER_FAILED: 500,
    ThumbnailErrorCode.CLIP_MISSING: 409,
    ThumbnailErrorCode.INVALID: 422,
}
_POLL_SECONDS = 0.5
_KEEP_ALIVE_POLLS = 30


class ThumbnailResponse(BaseModel):
    """The thumbnail of one clip."""

    position: int
    status: str
    error: str | None
    frame_count: int
    frame: int
    template: str
    # What the person typed (blank means the default) and what the default is.
    text: str
    default_text: str
    words: list[str]
    highlight: int | None
    version: int

    @classmethod
    def from_view(cls, view: ThumbnailView) -> ThumbnailResponse:
        """Convert the application object into its API shape."""
        record = view.record
        design = record.design if record else Design()
        return cls(
            position=view.position,
            status=view.status.value,
            error=record.error if record else None,
            frame_count=len(record.frames) if record else 0,
            frame=design.frame,
            template=design.template.value,
            text=design.text,
            default_text=record.default_text if record else "",
            words=list(view.words),
            highlight=view.highlight,
            version=record.version if record else 0,
        )


class ThumbnailsResponse(BaseModel):
    """The thumbnails of a job's finished clips."""

    items: list[ThumbnailResponse]
    # True while something is waiting or being made.
    busy: bool


class MakeThumbnailsBody(BaseModel):
    """Make one clip's thumbnail again, or (without a position) every missing one."""

    position: int | None = None


class DesignBody(BaseModel):
    """The person's choice for one thumbnail."""

    frame: int = Field(ge=0)
    template: ThumbnailTemplate
    text: str = Field(max_length=MAX_TEXT_LENGTH)
    highlight: int | None = Field(default=None, ge=0)


def thumbnail_error_response(_: Request, error: Exception) -> JSONResponse:
    """Turn a `ThumbnailError` into a JSON answer with a stable code."""
    assert isinstance(error, ThumbnailError)
    body = ErrorResponse(error=ErrorBody(code=error.code.value, detail=error.detail))
    return JSONResponse(status_code=_STATUS_BY_CODE[error.code], content=body.model_dump())


def _list(views: list[ThumbnailView]) -> ThumbnailsResponse:
    """The list answer; busy while any clip is waiting or being made."""
    working = (ThumbnailStatus.WAITING, ThumbnailStatus.MAKING)
    return ThumbnailsResponse(
        items=[ThumbnailResponse.from_view(view) for view in views],
        busy=any(view.status in working for view in views),
    )


@router.get("/{job_id}/shorts-thumbnails", response_model=ThumbnailsResponse)
def read_thumbnails(job_id: str, runtime: RuntimeDep) -> ThumbnailsResponse:
    """The thumbnails of every finished clip."""
    return _list(runtime.shorts.views(job_id))


@router.post("/{job_id}/shorts-thumbnails", response_model=ThumbnailsResponse)
def make_thumbnails(
    job_id: str, runtime: RuntimeDep, body: MakeThumbnailsBody | None = None
) -> ThumbnailsResponse:
    """Queue one clip, or every finished clip that has no thumbnail."""
    runtime.shorts.request(job_id, body.position if body else None)
    return _list(runtime.shorts.views(job_id))


@router.get("/{job_id}/shorts-thumbnails/events")
async def thumbnail_events(job_id: str, runtime: RuntimeDep) -> StreamingResponse:
    """The whole list as Server-Sent Events: now, then on every change until nothing is left."""
    runtime.shorts.views(job_id)

    async def stream() -> AsyncIterator[str]:
        """Send when something changed; a heartbeat keeps the connection open."""
        seen = -1
        quiet = 0
        while True:
            revision = runtime.shorts.revision
            if revision != seen:
                seen, quiet = revision, 0
                answer = _list(runtime.shorts.views(job_id))
                yield f"data: {answer.model_dump_json()}\n\n"
                if not answer.busy:
                    return
            quiet += 1
            if quiet >= _KEEP_ALIVE_POLLS:
                quiet = 0
                yield ": keep-alive\n\n"
            await asyncio.sleep(_POLL_SECONDS)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@router.put("/{job_id}/clips/{position}/shorts-thumbnail", response_model=ThumbnailResponse)
def change_thumbnail(
    job_id: str, position: int, body: DesignBody, runtime: RuntimeDep
) -> ThumbnailResponse:
    """Apply a choice and write the picture again (one still picture, well under a second)."""
    design = Design(body.frame, body.template, body.text, body.highlight)
    return ThumbnailResponse.from_view(runtime.shorts.change(job_id, position, design))


@router.get("/{job_id}/clips/{position}/shorts-thumbnail")
def read_thumbnail(
    job_id: str, position: int, runtime: RuntimeDep, download: bool = False
) -> FileResponse:
    """The finished JPEG; with `download=true` the browser saves it."""
    path = runtime.shorts.file(job_id, position)
    return FileResponse(
        path,
        media_type="image/jpeg",
        filename=path.name,
        content_disposition_type="attachment" if download else "inline",
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/{job_id}/clips/{position}/shorts-thumbnail/frames/{index}")
def read_frame(job_id: str, position: int, index: int, runtime: RuntimeDep) -> FileResponse:
    """One of the offered frames, without text."""
    path = runtime.shorts.frame_file(job_id, position, index)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})
