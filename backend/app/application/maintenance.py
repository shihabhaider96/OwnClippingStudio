"""Housekeeping: temporary files and pictures nobody needs any more.

Finished clips are never touched. Kept downloads are only removed when the person asks for it.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from app.application.caption_service import CaptionService
from app.application.heavy_work import HeavySlot
from app.application.job_ports import CancelToken, JobFolders, JobRepository
from app.application.job_runner import PART_CLIP_PATTERN, delete_path
from app.application.source_ports import SourceRepository
from app.application.style_preview import StylePreviewService
from app.domain.download_plan import is_finished_download
from app.domain.job import ClipStatus, JobError, JobErrorCode

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DiskUsage:
    """Bytes that can be freed: temporary files, and the downloads kept on purpose."""

    temporary_bytes: int
    kept_bytes: int


def size_of(path: Path) -> int:
    """Bytes of a file, or of everything inside a folder; what cannot be read counts as 0."""
    try:
        if path.is_dir():
            return sum(size_of(child) for child in path.iterdir())
        return path.stat().st_size
    except OSError:
        return 0


def _files_in(folder: Path, pattern: str = "*") -> list[Path]:
    """What matches `pattern` in a folder that may not exist yet."""
    return list(folder.glob(pattern)) if folder.is_dir() else []


def _is_kept_download(path: Path) -> bool:
    """True for a finished full download in the cache (`<key>.<extension>`)."""
    return path.is_file() and is_finished_download(path.name, path.name.split(".", 1)[0])


def temporary_paths(folders: JobFolders) -> list[Path]:
    """Everything that can be deleted at any time while nothing is being made."""
    unfinished_cache = [path for path in _files_in(folders.cache) if not _is_kept_download(path)]
    return [
        *_files_in(folders.temp),
        # Only what a stopped search left: clearing is refused while one runs.
        *_files_in(folders.moments),
        *_files_in(folders.output, PART_CLIP_PATTERN),
        *unfinished_cache,
        *_files_in(folders.thumbnails),
        *_files_in(folders.models, "*/*.part"),
    ]


def kept_paths(folders: JobFolders) -> list[Path]:
    """The full downloads kept for later clips."""
    return [path for path in _files_in(folders.cache) if _is_kept_download(path)]


def measure(folders: JobFolders) -> DiskUsage:
    """How much space temporary files and kept downloads take."""
    return DiskUsage(
        sum(size_of(path) for path in temporary_paths(folders)),
        sum(size_of(path) for path in kept_paths(folders)),
    )


class RemoveStaleFiles:
    """At the start of the app: delete pictures of clips that no longer exist and half files.

    The temp folder, half clips and half downloads are emptied by `ResumeJobs`.
    """

    def __init__(self, jobs: JobRepository, sources: SourceRepository, folders: JobFolders) -> None:
        """Wire the stores that say which pictures are still shown."""
        self._jobs = jobs
        self._sources = sources
        self._folders = folders

    def execute(self) -> int:
        """Delete the stale files and return how many there were."""
        wanted = {
            f"{job.id}_{clip.position}.jpg"
            for job in self._jobs.recent()
            for clip in job.clips
            if clip.status is ClipStatus.DONE
        }
        source = self._sources.current()
        if source is not None:
            wanted.add(f"source_{source.id}.jpg")
        stale = [
            path for path in _files_in(self._folders.thumbnails) if path.name not in wanted
        ] + _files_in(self._folders.models, "*/*.part")
        kept = {
            clip.id
            for job in self._jobs.recent()
            for clip in job.clips
            if clip.status is ClipStatus.DONE
        }
        stale += [p for p in _files_in(self._folders.shorts_frames) if p.name not in kept]
        for path in stale:
            delete_path(path)
        if stale:
            logger.info("Removed %s stale files", len(stale))
        return len(stale)


class Housekeeping:
    """What the Settings panel does with files; refused while something is being made."""

    def __init__(
        self,
        jobs: JobRepository,
        captions: CaptionService,
        previews: StylePreviewService,
        slot: HeavySlot,
        folders: JobFolders,
        is_moving: Callable[[], bool],
    ) -> None:
        """Wire what has to be idle, and the folders."""
        self._jobs = jobs
        self._captions = captions
        self._previews = previews
        self._slot = slot
        self._folders = folders
        self._is_moving = is_moving

    def usage(self) -> DiskUsage:
        """How much could be freed."""
        return measure(self._folders)

    def clear(self, include_kept: bool) -> int:
        """Delete the temporary files (and, when asked, the kept downloads).

        Returns the bytes actually freed.

        Raises:
            JobError: `BUSY` while clips or captions are being made.
        """
        with self.exclusive():
            before = measure(self._folders)
            paths = temporary_paths(self._folders)
            if include_kept:
                paths += kept_paths(self._folders)
            for path in paths:
                delete_path(path)
            after = measure(self._folders)
        freed = before.temporary_bytes - after.temporary_bytes
        if include_kept:
            freed += before.kept_bytes - after.kept_bytes
        return max(0, freed)

    @contextmanager
    def exclusive(self) -> Iterator[None]:
        """Keep every heavy job away while files or tools are changed.

        A preview is cancelled (it can be made again); clips and captions are never stopped.

        Raises:
            JobError: `BUSY` while clips or captions are being made or the work folder moves.
        """
        if self._is_moving() or self._jobs.active() or self._captions.is_writing:
            raise JobError(JobErrorCode.BUSY)
        self._previews.cancel()
        with self._slot.hold(CancelToken()):
            yield
