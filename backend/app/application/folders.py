"""The clips folder and the work folder: which are used, and changing them.

Changing the work folder moves the models and kept downloads along, so nothing has to be downloaded
twice. The move runs on its own thread and holds the heavy slot, so no clip, preview or caption job
touches the files meanwhile; jobs started during a move simply wait for it.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.application.caption_service import CaptionService
from app.application.heavy_work import HeavySlot
from app.application.job_ports import (
    Cancelled,
    CancelToken,
    DiskSpace,
    JobFolders,
    JobRepository,
)
from app.application.storage_ports import FolderSystem, StorageSettings
from app.application.style_preview import StylePreviewService
from app.domain.disk_estimate import RESERVE_BYTES
from app.domain.job import JobError, JobErrorCode
from app.domain.storage import (
    FolderNote,
    StorageError,
    StorageErrorCode,
    check_clips_folder,
    check_work_move,
    is_own_work_folder,
    work_folder_inside,
)

logger = logging.getLogger(__name__)

# How long starting a move waits for a cancelled preview to give the heavy slot back.
_SLOT_WAIT_SECONDS = 30
_STOP_TIMEOUT_SECONDS = 10


@dataclass(frozen=True, slots=True)
class FolderDefaults:
    """Where folders go while nothing was chosen.

    The preferred folders (on drive F) are used when their drive exists; the fallbacks are the
    places the app used before. Test setups have no preferred folders at all.
    """

    work_fallback: Path
    clips_fallback: Path
    preferred_work: Path | None = None
    preferred_clips: Path | None = None


class MoveStatus(StrEnum):
    """Where moving the work folder is."""

    IDLE = "idle"
    MOVING = "moving"
    DONE = "done"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class MoveState:
    """What the frontend is told about a move; `error` is a stable code."""

    status: MoveStatus = MoveStatus.IDLE
    percent: float = 0.0
    target: str | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class FolderView:
    """One folder as the Settings panel shows it."""

    path: Path
    free_bytes: int
    # Set when another folder than the wanted one is in use, with the wanted one.
    note: FolderNote | None
    wanted: Path | None


@dataclass(frozen=True, slots=True)
class FoldersView:
    """Both folders and the move."""

    clips: FolderView
    work: FolderView
    move: MoveState


class FolderService:
    """Decides which folders are used and changes them while nothing is being made."""

    def __init__(
        self,
        settings: StorageSettings,
        folders: JobFolders,
        defaults: FolderDefaults,
        system: FolderSystem,
        disk: DiskSpace,
        jobs: JobRepository,
        captions: CaptionService,
        previews: StylePreviewService,
        slot: HeavySlot,
        also_busy: Callable[[], bool] = lambda: False,
    ) -> None:
        """Wire the saved choices, the folders everybody reads, and what has to be idle.

        `also_busy` tells about other work that uses the work folder (a search for moments).
        """
        self._settings = settings
        self._folders = folders
        self._defaults = defaults
        self._system = system
        self._disk = disk
        self._jobs = jobs
        self._captions = captions
        self._previews = previews
        self._slot = slot
        self._also_busy = also_busy
        self._lock = threading.Lock()
        self._move = MoveState()
        self._token: CancelToken | None = None
        self._thread: threading.Thread | None = None
        self._pending: Path | None = None
        self._clips_note: tuple[FolderNote, Path] | None = None
        self._work_note: tuple[FolderNote, Path] | None = None

    # Start of the app.

    def apply_saved(self) -> None:
        """At the start: choose both folders.

        Never fails: a folder that cannot be used is replaced by the fallback and noted.
        """
        self._pending = self._apply_work()
        self._apply_clips()

    def move_pending(self) -> None:
        """After the clean-up at the start: take existing files into a newly adopted work folder."""
        pending, self._pending = self._pending, None
        if pending is not None:
            logger.info("Moving the work folder to %s", pending)
            self._begin_move(pending)

    def _apply_work(self) -> Path | None:
        """Set the work folder; returns a folder the existing files still have to move to."""
        fallback = self._defaults.work_fallback
        saved = self._settings.work_folder()
        wanted = Path(saved) if saved else self._defaults.preferred_work
        self._folders.work, self._work_note = fallback, None
        if wanted is None or wanted == fallback:
            return None
        if not self._system.drive_exists(wanted):
            self._work_note = (FolderNote.DRIVE_MISSING, wanted)
            return None
        try:
            if saved:
                if not is_own_work_folder(self._system.entries(wanted)):
                    raise StorageError(StorageErrorCode.NOT_WRITABLE, "It holds other files.")
                target = wanted
            else:
                target = self._own_folder(wanted)
            self._system.prepare(target)
            if not saved and self._system.has_movable_files(fallback):
                return target
            self._system.mark_work_folder(target)
        except (StorageError, OSError):
            logger.warning("The work folder %s cannot be used", wanted, exc_info=True)
            self._work_note = (FolderNote.UNAVAILABLE, wanted)
            return None
        self._folders.work = target
        self._settings.set_work_folder(str(target))
        return None

    def _apply_clips(self) -> None:
        """Set the clips folder and remember which folders clips may be played from."""
        fallback = self._defaults.clips_fallback
        saved = self._settings.clips_folder()
        wanted = Path(saved) if saved else self._defaults.preferred_clips
        chosen, self._clips_note = fallback, None
        if wanted is not None and wanted != fallback:
            if not self._system.drive_exists(wanted):
                self._clips_note = (FolderNote.DRIVE_MISSING, wanted)
            else:
                try:
                    self._system.prepare(wanted)
                    chosen = wanted
                except (StorageError, OSError):
                    logger.warning("The clips folder %s cannot be used", wanted, exc_info=True)
                    self._clips_note = (FolderNote.UNAVAILABLE, wanted)
        self._use_clips_folder(chosen)

    def _use_clips_folder(self, chosen: Path) -> None:
        """Write new clips into `chosen`; clips in every folder used before keep playing."""
        self._settings.remember_clips_folder(str(chosen))
        known = [
            *(Path(path) for path in self._settings.used_clips_folders()),
            self._defaults.clips_fallback,
            self._defaults.preferred_clips,
        ]
        self._folders.output = chosen
        self._folders.earlier_outputs = tuple(
            dict.fromkeys(path for path in known if path is not None and path != chosen)
        )

    # The Settings panel.

    @property
    def is_moving(self) -> bool:
        """True while the work folder is being moved."""
        with self._lock:
            return self._move.status is MoveStatus.MOVING

    def move_state(self) -> MoveState:
        """How far the move is."""
        with self._lock:
            return self._move

    def view(self) -> FoldersView:
        """Both folders with their free space, and the move."""
        return FoldersView(
            self._folder_view(self._folders.output, self._clips_note),
            self._folder_view(self._folders.work, self._work_note),
            self.move_state(),
        )

    def choose_clips_folder(self, text: str) -> None:
        """Write new clips into another folder. Existing clips stay where they are.

        Raises:
            JobError: `BUSY` while something is being made or moved.
            StorageError: `BAD_FOLDER`, `OVERLAPPING` or `NOT_WRITABLE`.
        """
        with self._while_idle():
            path = Path(text)
            check_clips_folder(path, self._folders.work)
            self._system.prepare(path)
            self._settings.set_clips_folder(str(path))
            self._clips_note = None
            self._use_clips_folder(path)

    def move_work_folder(self, text: str) -> None:
        """Start moving the work folder. A folder holding other things gets a subfolder.

        Raises:
            JobError: `BUSY` while something is being made or moved.
            StorageError: `BAD_FOLDER`, `OVERLAPPING`, `NOT_WRITABLE` or `NOT_ENOUGH_SPACE`.
        """
        with self._while_idle():
            chosen = Path(text)
            if not chosen.is_absolute():
                raise StorageError(StorageErrorCode.BAD_FOLDER, text)
            current = self._folders.work
            target = chosen if chosen == current else self._own_folder(chosen)
            if target == current:
                # Choosing the folder in use confirms it, so a note about another one goes away.
                self._settings.set_work_folder(str(current))
                self._work_note = None
                return
            check_work_move(current, target, self._folders.output)
            self._system.prepare(target)
            self._check_space(current, target)
            self._begin_move(target)

    def stop(self) -> None:
        """The app is closing: stop a move, which puts everything back."""
        with self._lock:
            token, thread = self._token, self._thread
        if token is not None:
            token.interrupt()
        if thread is not None:
            thread.join(_STOP_TIMEOUT_SECONDS)

    def wait_until_idle(self, timeout: float) -> bool:
        """Block until no move runs (used by tests); False on timeout."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return thread is None or not thread.is_alive()

    @contextmanager
    def _while_idle(self) -> Iterator[None]:
        """Keep new jobs out while a folder is changed.

        Raises:
            JobError: `BUSY`.
        """
        busy = self.is_moving or self._captions.is_writing or self._also_busy()
        if busy or self._jobs.active():
            raise JobError(JobErrorCode.BUSY)
        # A preview can be made again, and it reads from the work folder.
        self._previews.cancel()
        yield

    def _own_folder(self, chosen: Path) -> Path:
        """`chosen`, or a subfolder of it when it holds things that are not the app's."""
        if chosen == self._defaults.work_fallback:
            return chosen
        if is_own_work_folder(self._system.entries(chosen)):
            return chosen
        return work_folder_inside(chosen)

    def _check_space(self, current: Path, target: Path) -> None:
        """Refuse a move to a drive that is too full (a move within one drive needs no room).

        Raises:
            StorageError: `NOT_ENOUGH_SPACE`.
        """
        if self._disk.same_drive(current, target):
            return
        needed = self._system.movable_bytes(current) + RESERVE_BYTES
        free = self._disk.free_bytes(target)
        if free < needed:
            raise StorageError(StorageErrorCode.NOT_ENOUGH_SPACE, f"needed={needed};free={free}")

    def _begin_move(self, target: Path) -> None:
        """Start the move thread and wait until it holds the heavy slot."""
        token = CancelToken()
        holding = threading.Event()
        thread = threading.Thread(
            target=self._run_move, args=(target, token, holding), name="move", daemon=True
        )
        with self._lock:
            self._token, self._thread = token, thread
            self._move = MoveState(MoveStatus.MOVING, 0.0, str(target))
        thread.start()
        # So that a job or caption job started right after cannot slip in before the move.
        holding.wait(_SLOT_WAIT_SECONDS)

    def _run_move(self, target: Path, token: CancelToken, holding: threading.Event) -> None:
        """Move the files, switch over, then clear the old folder."""
        try:
            with self._slot.hold(token) as held:
                holding.set()
                if not held:
                    raise Cancelled
                self._switch_to(target, token)
            self._set_move(MoveState(MoveStatus.DONE, 100.0, str(target)))
        except Cancelled:
            logger.info("Moving the work folder was stopped")
            self._set_move(MoveState())
        except StorageError as error:
            logger.warning("Moving the work folder failed: %s %s", error.code, error.detail)
            self._fail_move(target, error.code)
        except Exception:
            logger.exception("Moving the work folder crashed")
            self._fail_move(target, StorageErrorCode.MOVE_FAILED)
        finally:
            holding.set()

    def _switch_to(self, target: Path, token: CancelToken) -> None:
        """Copy or rename into `target`, then make it the work folder."""

        def report(fraction: float | None) -> None:
            """Keep the percentage the stream sends."""
            percent = round(min(max(fraction or 0.0, 0.0), 1.0) * 100, 1)
            self._set_move(MoveState(MoveStatus.MOVING, percent, str(target)))

        move = self._system.move(self._folders.work, target, report, token)
        try:
            self._system.mark_work_folder(target)
            self._settings.set_work_folder(str(target))
        except Exception:
            move.undo()
            raise
        self._folders.work = target
        self._folders.create()
        self._work_note = None
        move.finish()

    def _fail_move(self, target: Path, code: StorageErrorCode) -> None:
        """Record a failed move; the old folder stays in use."""
        self._set_move(MoveState(MoveStatus.FAILED, 0.0, str(target), code.value))

    def _set_move(self, state: MoveState) -> None:
        """Replace the move state."""
        with self._lock:
            self._move = state

    def _folder_view(self, path: Path, note: tuple[FolderNote, Path] | None) -> FolderView:
        """A folder with its free space and the note about it."""
        try:
            free = self._disk.free_bytes(path)
        except OSError:
            free = 0
        return FolderView(path, free, note[0] if note else None, note[1] if note else None)
