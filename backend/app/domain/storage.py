"""Rules about the folders the app writes into (pure: nothing is read or written here).

The work folder is emptied in places (temporary files, half downloads), so the app only ever uses a
folder that is its own: a new or empty one, or one that carries its marker file. Anything else the
person picks gets a subfolder, so nothing of theirs can be deleted.
"""

from __future__ import annotations

from collections.abc import Collection
from enum import StrEnum
from pathlib import Path

WORK_MARKER = ".ownclipping-work"
WORK_SUBFOLDER = "OwnClipping Data"
# What the app keeps inside its work folder.
TEMP_NAME = "temp"
CACHE_NAME = "cache"
MODELS_NAME = "models"
THUMBNAILS_NAME = "thumbnails"
# The frames offered for Shorts thumbnails, kept so another one can be chosen later.
SHORTS_NAME = "shorts-frames"
# The sound of videos while they are searched for moments.
MOMENTS_NAME = "moments"
# Moved along when the work folder changes; temporary files are not worth moving.
MOVED_NAMES = (MODELS_NAME, CACHE_NAME, THUMBNAILS_NAME, SHORTS_NAME)
_WORK_NAMES = (TEMP_NAME, MOMENTS_NAME, *MOVED_NAMES)


class StorageErrorCode(StrEnum):
    """Why a folder cannot be used. The frontend maps each code to a friendly message."""

    BAD_FOLDER = "bad_folder"
    NOT_WRITABLE = "folder_not_writable"
    OVERLAPPING = "folders_overlap"
    NOT_ENOUGH_SPACE = "not_enough_space_to_move"
    MOVE_FAILED = "move_failed"


class StorageError(Exception):
    """A folder problem with a stable code; `detail` is technical."""

    def __init__(self, code: StorageErrorCode, detail: str = "") -> None:
        """Keep the code and the detail."""
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


class FolderNote(StrEnum):
    """Why another folder than the wanted one is in use."""

    DRIVE_MISSING = "drive_missing"
    UNAVAILABLE = "folder_unavailable"


def is_own_work_folder(entries: Collection[str]) -> bool:
    """True when a folder with these entries may be used as it is."""
    return not entries or WORK_MARKER in entries


def work_folder_inside(chosen: Path) -> Path:
    """The folder used instead of a chosen one that holds other things."""
    return chosen / WORK_SUBFOLDER


def _contains(outer: Path, inner: Path) -> bool:
    """True when `inner` is `outer` or lies inside it (Windows paths ignore case)."""
    return inner == outer or inner.is_relative_to(outer)


def check_clips_folder(clips: Path, work: Path) -> None:
    """The clips folder must not lie where the app deletes or moves files.

    Raises:
        StorageError: `BAD_FOLDER` or `OVERLAPPING`.
    """
    if not clips.is_absolute():
        raise StorageError(StorageErrorCode.BAD_FOLDER, str(clips))
    if any(_contains(work / name, clips) for name in _WORK_NAMES):
        raise StorageError(StorageErrorCode.OVERLAPPING, str(clips))


def check_work_move(old: Path, new: Path, clips: Path) -> None:
    """A new work folder must be apart from the old one and must not swallow the clips folder.

    Raises:
        StorageError: `BAD_FOLDER` or `OVERLAPPING`.
    """
    if not new.is_absolute():
        raise StorageError(StorageErrorCode.BAD_FOLDER, str(new))
    # The old folder's own subfolders are what gets moved, so neither side may be inside them.
    for name in _WORK_NAMES:
        if _contains(old / name, new) or _contains(new / name, old):
            raise StorageError(StorageErrorCode.OVERLAPPING, str(new))
    check_clips_folder(clips, new)
