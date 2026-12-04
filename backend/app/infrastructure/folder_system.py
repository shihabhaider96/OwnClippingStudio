"""The file system behind the folder rules: checking folders and moving models and downloads."""

from __future__ import annotations

import errno
import logging
import os
import uuid
from collections.abc import Callable
from pathlib import Path

from app.application.job_ports import CancelToken, ProgressCallback
from app.application.storage_ports import FolderMove
from app.domain.storage import MOVED_NAMES, TEMP_NAME, WORK_MARKER, StorageError, StorageErrorCode

logger = logging.getLogger(__name__)

_CHUNK = 8 * 1024 * 1024
_PARTIAL = ".moving"
_MARKER_TEXT = "This folder is the work folder of OwnClipping Studio.\n"

SameDrive = Callable[[Path, Path], bool]


def _same_device(first: Path, second: Path) -> bool:
    """True when two existing folders are on the same drive."""
    return os.stat(first).st_dev == os.stat(second).st_dev


def _movable_files(work: Path) -> list[Path]:
    """The files worth taking along, relative to the work folder (half files are left behind)."""
    found: list[Path] = []
    for name in MOVED_NAMES:
        for path in sorted((work / name).rglob("*")):
            if path.is_file() and path.suffix not in (".part", _PARTIAL):
                found.append(path.relative_to(work))
    return found


def _remove_empty_folders(root: Path) -> None:
    """Remove `root` and its subfolders as far as they hold no files."""
    if not root.is_dir():
        return
    for path in sorted(root.rglob("*"), key=lambda item: len(item.parts), reverse=True):
        if path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    if not any(root.iterdir()):
        root.rmdir()


class _Move:
    """What was put into the new folder, so it can be completed or taken back."""

    def __init__(self, old: Path, new: Path) -> None:
        """Start with nothing moved."""
        self.old = old
        self.new = new
        # Renamed within one drive: the file is only in the new folder now.
        self.renamed: list[Path] = []
        # Copied to another drive (or already there): the old file still exists.
        self.copied: list[Path] = []
        # Of the copies, those this move created and may therefore delete again.
        self.created: list[Path] = []

    def finish(self) -> None:
        """Delete the old copies, the old temporary files and what became empty."""
        try:
            for relative in self.copied:
                (self.old / relative).unlink(missing_ok=True)
            for path in (self.old / TEMP_NAME).rglob("*"):
                if path.is_file():
                    path.unlink(missing_ok=True)
            for name in (TEMP_NAME, *MOVED_NAMES):
                for half in (self.old / name).rglob("*.part"):
                    half.unlink(missing_ok=True)
                _remove_empty_folders(self.old / name)
            (self.old / WORK_MARKER).unlink(missing_ok=True)
        except OSError:
            # The new folder is complete and in use; a locked leftover only costs space.
            logger.warning("Some old files stayed in %s", self.old, exc_info=True)

    def undo(self) -> None:
        """Rename back what was renamed and delete the copies this move made."""
        for relative in reversed(self.renamed):
            try:
                (self.old / relative).parent.mkdir(parents=True, exist_ok=True)
                os.replace(self.new / relative, self.old / relative)
            except OSError:
                logger.error("Could not move %s back from %s", relative, self.new, exc_info=True)
        for relative in self.created:
            try:
                (self.new / relative).unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not delete the copy of %s", relative, exc_info=True)
        for name in MOVED_NAMES:
            _remove_empty_folders(self.new / name)


class LocalFolderSystem:
    """Real folders on this PC."""

    def __init__(self, same_drive: SameDrive = _same_device) -> None:
        """Tests pass their own drive check to exercise the copy between drives."""
        self._same_drive = same_drive

    def drive_exists(self, path: Path) -> bool:
        """True when the drive of `path` is there."""
        return bool(path.anchor) and Path(path.anchor).exists()

    def entries(self, path: Path) -> list[str]:
        """The names inside a folder; empty when it does not exist.

        Raises:
            StorageError: `NOT_WRITABLE` when it exists but cannot be listed (or is a file).
        """
        if not path.exists():
            return []
        try:
            return [child.name for child in path.iterdir()]
        except OSError as error:
            raise StorageError(StorageErrorCode.NOT_WRITABLE, str(error)) from error

    def prepare(self, path: Path) -> None:
        """Create the folder and check that files can be written into it.

        Raises:
            StorageError: `NOT_WRITABLE`.
        """
        probe = path / f".write-test-{uuid.uuid4().hex}"
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe.write_bytes(b"ok")
            probe.unlink()
        except OSError as error:
            raise StorageError(StorageErrorCode.NOT_WRITABLE, str(error)) from error

    def mark_work_folder(self, path: Path) -> None:
        """Leave the marker that says this work folder belongs to the app."""
        marker = path / WORK_MARKER
        if not marker.is_file():
            marker.write_text(_MARKER_TEXT, encoding="utf-8")

    def movable_bytes(self, work: Path) -> int:
        """Bytes of models, kept downloads and thumbnails in a work folder."""
        return sum((work / relative).stat().st_size for relative in _movable_files(work))

    def has_movable_files(self, work: Path) -> bool:
        """True when there is anything to move."""
        return bool(_movable_files(work))

    def move(
        self, old: Path, new: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> FolderMove:
        """Put the movable files of `old` into `new`: renamed on one drive, copied between drives.

        A file that is already there with the same size is not copied again. Nothing is deleted
        before `finish()`; after a failure or a stop everything is as before.

        Raises:
            StorageError: `MOVE_FAILED` or `NOT_ENOUGH_SPACE`.
            Cancelled: when stopped.
        """
        move = _Move(old, new)
        try:
            files = _movable_files(old)
            sizes = {relative: (old / relative).stat().st_size for relative in files}
            total = sum(sizes.values()) or 1
            done = 0
            rename = bool(files) and self._same_drive(old, new)
            for relative in files:
                cancel.raise_if_cancelled()
                source, target = old / relative, new / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.is_file() and target.stat().st_size == sizes[relative]:
                    move.copied.append(relative)
                elif rename:
                    os.replace(source, target)
                    move.renamed.append(relative)
                else:
                    self._copy(source, target, done, total, on_progress, cancel)
                    move.copied.append(relative)
                    move.created.append(relative)
                done += sizes[relative]
                on_progress(done / total)
        except OSError as error:
            move.undo()
            code = (
                StorageErrorCode.NOT_ENOUGH_SPACE
                if error.errno == errno.ENOSPC
                else StorageErrorCode.MOVE_FAILED
            )
            raise StorageError(code, str(error)) from error
        except BaseException:
            move.undo()
            raise
        return move

    @staticmethod
    def _copy(
        source: Path,
        target: Path,
        done: int,
        total: int,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> None:
        """Copy one file in pieces; it only gets its real name once it is complete."""
        partial = target.with_name(target.name + _PARTIAL)
        try:
            with source.open("rb") as reading, partial.open("wb") as writing:
                copied = 0
                while chunk := reading.read(_CHUNK):
                    cancel.raise_if_cancelled()
                    writing.write(chunk)
                    copied += len(chunk)
                    on_progress((done + copied) / total)
            os.replace(partial, target)
        finally:
            partial.unlink(missing_ok=True)
