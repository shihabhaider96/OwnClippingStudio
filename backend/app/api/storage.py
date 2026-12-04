"""Routes of the Settings panel: the two folders and the graphics card."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from app.api.jobs import RuntimeDep
from app.api.schemas import (
    ErrorBody,
    ErrorResponse,
    FolderBody,
    FoldersResponse,
    GraphicsBody,
    GraphicsResponse,
    MoveResponse,
    PickedFolderResponse,
)
from app.application.folders import MoveStatus
from app.application.storage_ports import FolderPicker
from app.domain.storage import StorageError, StorageErrorCode
from app.infrastructure.folder_picker import TkFolderPicker

router = APIRouter(
    tags=["storage"],
    responses={status: {"model": ErrorResponse} for status in (400, 409, 507)},
)

_STATUS_BY_CODE: dict[StorageErrorCode, int] = {
    StorageErrorCode.BAD_FOLDER: 400,
    StorageErrorCode.NOT_WRITABLE: 400,
    StorageErrorCode.OVERLAPPING: 400,
    StorageErrorCode.NOT_ENOUGH_SPACE: 507,
    StorageErrorCode.MOVE_FAILED: 409,
}
_POLL_SECONDS = 0.5
_KEEP_ALIVE_SECONDS = 15


class FolderKind(StrEnum):
    """Which folder is being chosen."""

    CLIPS = "clips"
    WORK = "work"


class PickFolderBody(BaseModel):
    """Open the folder dialog for one of the two folders."""

    kind: FolderKind


_DIALOG_TITLES = {
    FolderKind.CLIPS: "Choose the folder for your clips",
    FolderKind.WORK: "Choose the work folder",
}


def storage_error_response(_: Request, error: Exception) -> JSONResponse:
    """Turn a `StorageError` into a JSON answer with a stable code."""
    assert isinstance(error, StorageError)
    body = ErrorResponse(error=ErrorBody(code=error.code.value, detail=error.detail))
    return JSONResponse(status_code=_STATUS_BY_CODE[error.code], content=body.model_dump())


def get_folder_picker() -> FolderPicker:
    """Native folder dialog; override in tests."""
    return TkFolderPicker()


@router.get("/folders", response_model=FoldersResponse)
def read_folders(runtime: RuntimeDep) -> FoldersResponse:
    """The clips folder and the work folder, with their free space."""
    return FoldersResponse.from_domain(runtime.storage.view())


@router.post("/folders/pick", response_model=PickedFolderResponse)
def pick_folder(
    body: PickFolderBody,
    runtime: RuntimeDep,
    picker: Annotated[FolderPicker, Depends(get_folder_picker)],
) -> PickedFolderResponse:
    """Open the folder dialog on this PC; nothing changes yet."""
    folders = runtime.folders
    start = folders.output if body.kind is FolderKind.CLIPS else folders.work
    return PickedFolderResponse(path=picker.pick(_DIALOG_TITLES[body.kind], start))


@router.put("/folders/clips", response_model=FoldersResponse)
def choose_clips_folder(body: FolderBody, runtime: RuntimeDep) -> FoldersResponse:
    """Write new clips into another folder."""
    runtime.storage.choose_clips_folder(body.path)
    return FoldersResponse.from_domain(runtime.storage.view())


@router.post("/folders/work", response_model=FoldersResponse)
def move_work_folder(body: FolderBody, runtime: RuntimeDep) -> FoldersResponse:
    """Start moving the work folder, with the models and kept downloads."""
    runtime.storage.move_work_folder(body.path)
    return FoldersResponse.from_domain(runtime.storage.view())


@router.get("/folders/events")
async def move_events(runtime: RuntimeDep) -> StreamingResponse:
    """The move as Server-Sent Events: now, then every change until it ends."""

    async def stream() -> AsyncIterator[str]:
        """Send each new state, at most two per second; a heartbeat keeps the connection open."""
        last = None
        quiet = 0.0
        while True:
            state = runtime.storage.move_state()
            if state != last:
                last, quiet = state, 0.0
                yield f"data: {MoveResponse.from_domain(state).model_dump_json()}\n\n"
                if state.status is not MoveStatus.MOVING:
                    return
            elif quiet >= _KEEP_ALIVE_SECONDS:
                quiet = 0.0
                yield ": keep-alive\n\n"
            await asyncio.sleep(_POLL_SECONDS)
            quiet += _POLL_SECONDS

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@router.get("/graphics", response_model=GraphicsResponse)
def read_graphics(runtime: RuntimeDep) -> GraphicsResponse:
    """The graphics card and which parts of the app can use it."""
    runtime.graphics.start()
    return GraphicsResponse.from_domain(runtime.graphics.status())


@router.put("/graphics", response_model=GraphicsResponse)
def write_graphics(body: GraphicsBody, runtime: RuntimeDep) -> GraphicsResponse:
    """Turn the use of the graphics card on or off."""
    runtime.graphics.set_enabled(body.enabled)
    return GraphicsResponse.from_domain(runtime.graphics.status())
