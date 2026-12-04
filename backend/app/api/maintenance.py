"""Routes of the Settings panel: temporary files and the yt-dlp update."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.jobs import JobsDep, RuntimeDep
from app.api.schemas import (
    ClearFilesBody,
    ClearFilesResponse,
    ErrorResponse,
    TemporaryFilesResponse,
    UpdateYtDlpResponse,
)
from app.api.source import SettingsDep
from app.application.maintenance import DataFolders, Housekeeping
from app.application.source_ports import YtDlpUpdater
from app.application.source_use_cases import UpdateYtDlp
from app.infrastructure.ytdlp_update import PipYtDlpUpdater

router = APIRouter(
    tags=["maintenance"],
    responses={status: {"model": ErrorResponse} for status in (409, 502, 503)},
)


def get_updater() -> YtDlpUpdater:
    """yt-dlp updater (pip); override in tests."""
    return PipYtDlpUpdater()


def get_housekeeping(settings: SettingsDep, jobs: JobsDep, runtime: RuntimeDep) -> Housekeeping:
    """The file housekeeping of the running app."""
    folders = DataFolders(runtime.folders, settings.thumbnails_dir, settings.models_dir)
    return Housekeeping(jobs, runtime.captions, runtime.previews, runtime.slot, folders)


HousekeepingDep = Annotated[Housekeeping, Depends(get_housekeeping)]


@router.get("/temporary-files", response_model=TemporaryFilesResponse)
def read_temporary_files(housekeeping: HousekeepingDep) -> TemporaryFilesResponse:
    """How much space temporary files and kept downloads take."""
    usage = housekeeping.usage()
    return TemporaryFilesResponse(
        temporary_bytes=usage.temporary_bytes, kept_bytes=usage.kept_bytes
    )


@router.post("/temporary-files/clear", response_model=ClearFilesResponse)
def clear_temporary_files(
    body: ClearFilesBody, housekeeping: HousekeepingDep
) -> ClearFilesResponse:
    """Delete the temporary files (and the kept downloads when asked)."""
    freed = housekeeping.clear(body.include_kept)
    usage = housekeeping.usage()
    return ClearFilesResponse(
        freed_bytes=freed, temporary_bytes=usage.temporary_bytes, kept_bytes=usage.kept_bytes
    )


@router.post("/tools/yt-dlp/update", response_model=UpdateYtDlpResponse)
def update_yt_dlp(
    updater: Annotated[YtDlpUpdater, Depends(get_updater)], housekeeping: HousekeepingDep
) -> UpdateYtDlpResponse:
    """Update yt-dlp (the usual fix when a site changed) and report the new version.

    Refused while clips or captions are being made, because they run yt-dlp.
    """
    with housekeeping.exclusive():
        version = UpdateYtDlp(updater).execute()
    return UpdateYtDlpResponse(version=version)
