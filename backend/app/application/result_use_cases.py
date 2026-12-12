"""Use cases of the Results screen: clip files, delete, retry, open folder, storage numbers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.application.clip_pipeline import subtitle_path
from app.application.job_ports import (
    DiskSpace,
    EventPublisher,
    FolderOpener,
    JobFolders,
    JobRepository,
    ThumbnailMaker,
)
from app.application.job_use_cases import GetJob, snapshot_event
from app.application.job_worker import JobWorker
from app.domain.job import ClipJob, ClipStatus, Job, JobError, JobErrorCode, JobStatus


def find_clip(job: Job, position: int) -> ClipJob:
    """The clip with this number.

    Raises:
        JobError: `CLIP_NOT_FOUND`.
    """
    clip = next((item for item in job.clips if item.position == position), None)
    if clip is None:
        raise JobError(JobErrorCode.CLIP_NOT_FOUND, f"{job.id}/{position}")
    return clip


def file_size(path: str | None) -> int | None:
    """Size of a clip file in bytes, or `None` when it is gone (for example deleted by hand)."""
    if not path:
        return None
    try:
        return Path(path).stat().st_size
    except OSError:
        return None


def clip_file(job: Job, position: int, folders: JobFolders) -> Path:
    """The finished clip file, only ever from a folder this app writes (or wrote) clips into.

    Raises:
        JobError: `CLIP_NOT_FOUND` for an unknown clip, `CLIP_NOT_READY` when it has no file.
    """
    clip = find_clip(job, position)
    if clip.status is not ClipStatus.DONE or not clip.output_path:
        raise JobError(JobErrorCode.CLIP_NOT_READY, f"{job.id}/{position}")
    path = Path(clip.output_path).resolve()
    if not folders.is_clip_location(path) or not path.is_file():
        raise JobError(JobErrorCode.CLIP_NOT_READY, f"{job.id}/{position}")
    return path


class DeleteClip:
    """Remove a finished clip's file. The row stays (as `deleted`) so clip numbers never change."""

    def __init__(
        self,
        jobs: JobRepository,
        folders: JobFolders,
        thumbnails: ThumbnailMaker,
        forget_shorts: Callable[[str, Path | None], None] | None = None,
    ) -> None:
        """Wire the store, the folders, the small pictures and the Shorts thumbnails."""
        self._forget_shorts = forget_shorts
        self._jobs = jobs
        self._folders = folders
        self._thumbnails = thumbnails

    def execute(self, job_id: str, position: int) -> Job:
        """Delete the file and mark the clip.

        Raises:
            JobError: `NOT_FOUND`, `CLIP_NOT_FOUND`, or `CLIP_NOT_READY` (clip not done).
        """
        job = GetJob(self._jobs).by_id(job_id)
        clip = find_clip(job, position)
        if clip.status is not ClipStatus.DONE:
            raise JobError(JobErrorCode.CLIP_NOT_READY, f"{job_id}/{position}")
        if self._forget_shorts is not None:
            self._forget_shorts(clip.id, Path(clip.output_path) if clip.output_path else None)
        if clip.output_path:
            path = Path(clip.output_path).resolve()
            # Only files in folders this app wrote clips into are ever deleted.
            if self._folders.is_clip_location(path):
                path.unlink(missing_ok=True)
                subtitle_path(path).unlink(missing_ok=True)
        self._thumbnails.forget(f"{job_id}_{position}")
        clip.status = ClipStatus.DELETED
        clip.output_path = None
        self._jobs.save_clip(clip)
        return job


class RetryClips:
    """Make failed clips again. Finished clips are kept and skipped."""

    def __init__(self, jobs: JobRepository, worker: JobWorker, publisher: EventPublisher) -> None:
        """Wire the store, the worker and the progress stream."""
        self._jobs = jobs
        self._worker = worker
        self._publisher = publisher

    def execute(self, job_id: str, position: int | None = None) -> Job:
        """Queue the failed clip `position`, or every failed clip when `position` is `None`.

        Raises:
            JobError: `NOT_FOUND`, `JOB_RUNNING` while any job works, `NOTHING_TO_RETRY`.
        """
        with self._worker.admission:
            return self._requeue(job_id, position)

    def _requeue(self, job_id: str, position: int | None) -> Job:
        """`execute` while holding the admission lock."""
        job = GetJob(self._jobs).by_id(job_id)
        if self._jobs.active():
            raise JobError(JobErrorCode.JOB_RUNNING)
        chosen = [
            clip
            for clip in job.clips
            if clip.status is ClipStatus.FAILED and (position is None or clip.position == position)
        ]
        if not chosen:
            raise JobError(JobErrorCode.NOTHING_TO_RETRY, f"{job_id}/{position}")
        for clip in chosen:
            clip.status = ClipStatus.QUEUED
            clip.error = None
            clip.progress = 0.0
            clip.step = None
            self._jobs.save_clip(clip)
        job.status, job.step, job.error = JobStatus.QUEUED, None, None
        self._jobs.set_job_state(job.id, JobStatus.QUEUED, None, None)
        self._publisher.publish(snapshot_event(job))
        self._worker.enqueue(job.id)
        return job


class OpenFolder:
    """Show the clips folder in the file manager, with a clip highlighted when asked."""

    def __init__(self, jobs: JobRepository, folders: JobFolders, opener: FolderOpener) -> None:
        """Wire the store, the folders and the opener."""
        self._jobs = jobs
        self._folders = folders
        self._opener = opener

    def execute(self, job_id: str, position: int | None = None) -> None:
        """Open the folder that holds the clip, which may be an earlier clips folder.

        A clip whose file is gone just opens the current folder.


        Raises:
            JobError: `NOT_FOUND` or `CLIP_NOT_FOUND`.
        """
        job = GetJob(self._jobs).by_id(job_id)
        selected: Path | None = None
        if position is not None:
            clip = find_clip(job, position)
            if clip.output_path and file_size(clip.output_path) is not None:
                selected = Path(clip.output_path)
        self._opener.open(selected.parent if selected else self._folders.output, selected)


@dataclass(frozen=True, slots=True)
class StorageInfo:
    """The numbers of the small "Storage" note."""

    free_bytes: int
    today_bytes: int
    today_clips: int


class ReadStorage:
    """Free disk space and how much the clips made today take."""

    def __init__(self, jobs: JobRepository, folders: JobFolders, disk: DiskSpace) -> None:
        """Wire the store, the folders and the disk."""
        self._jobs = jobs
        self._folders = folders
        self._disk = disk

    def execute(self, now: datetime | None = None) -> StorageInfo:
        """Count the files of clips made since midnight (local time) that still exist."""
        moment = (now or datetime.now().astimezone()).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        sizes = [
            size
            for job in self._jobs.created_since(moment.astimezone(UTC).isoformat())
            for clip in job.clips
            if clip.status is ClipStatus.DONE and (size := file_size(clip.output_path)) is not None
        ]
        return StorageInfo(self._disk.free_bytes(self._folders.output), sum(sizes), len(sizes))
