"""Interfaces (ports) of the folders and the graphics card; infrastructure has the real ones."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.application.job_ports import CancelToken, ProgressCallback
from app.domain.graphics import GpuInfo, GpuPart


class StorageSettings(Protocol):
    """The saved choices about folders and the graphics card."""

    def clips_folder(self) -> str | None:
        """The chosen clips folder, or `None` while the default applies."""

    def set_clips_folder(self, path: str) -> None:
        """Choose the clips folder."""

    def work_folder(self) -> str | None:
        """The work folder in use since it was first set up, or `None`."""

    def set_work_folder(self, path: str) -> None:
        """Remember the work folder."""

    def used_clips_folders(self) -> list[str]:
        """Every folder clips were written into."""

    def remember_clips_folder(self, path: str) -> None:
        """Add a folder to the ones clips may be played from."""

    def use_gpu(self) -> bool:
        """The "Use graphics card" switch; on by default."""

    def set_use_gpu(self, value: bool) -> None:
        """Change the switch."""


class FolderMove(Protocol):
    """Files that were put into a new work folder; the old ones are still there."""

    def finish(self) -> None:
        """The new folder is in use: remove what is left in the old one."""

    def undo(self) -> None:
        """The new folder will not be used: put everything back."""


class FolderSystem(Protocol):
    """What the folder rules need from the file system."""

    def drive_exists(self, path: Path) -> bool:
        """True when the drive of `path` is there."""

    def entries(self, path: Path) -> list[str]:
        """The names inside a folder; empty when it does not exist."""

    def prepare(self, path: Path) -> None:
        """Create the folder and check that files can be written into it.

        Raises:
            StorageError: `NOT_WRITABLE`.
        """

    def mark_work_folder(self, path: Path) -> None:
        """Leave the marker that says this work folder belongs to the app."""

    def movable_bytes(self, work: Path) -> int:
        """Bytes of models, kept downloads and thumbnails in a work folder."""

    def has_movable_files(self, work: Path) -> bool:
        """True when there is anything to move."""

    def move(
        self, old: Path, new: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> FolderMove:
        """Put models, kept downloads and thumbnails of `old` into `new`.

        Nothing is deleted yet. After a failure or a stop everything is as before.

        Raises:
            StorageError: `MOVE_FAILED` or `NOT_ENOUGH_SPACE`.
            Cancelled: when stopped.
        """


class FolderPicker(Protocol):
    """Lets the person choose a folder on this PC."""

    def pick(self, title: str, start: Path) -> str | None:
        """Show a dialog starting at `start`; `None` when it was cancelled."""


class GraphicsProbe(Protocol):
    """Looks at the graphics card and tries what the app wants to do with it."""

    def read_gpu(self) -> GpuInfo | None:
        """The card and its free memory right now, or `None` without a usable driver."""

    def check_export(self) -> GpuPart:
        """Can FFmpeg encode a clip on the card?"""

    def check_captions(self) -> GpuPart:
        """Can speech to text run on the card, and with which number format?"""
