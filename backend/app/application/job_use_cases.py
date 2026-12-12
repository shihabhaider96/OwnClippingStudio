"""Use cases of the processing engine: start, read, cancel and resume jobs."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.application.caption_ports import CaptionRepository
from app.application.caption_service import CaptionService
from app.application.caption_use_cases import belongs_to, usable_captions
from app.application.job_ports import (
    AppSettingsRepository,
    DiskSpace,
    EventPublisher,
    JobFolders,
    JobRepository,
)
from app.application.job_runner import cleanup_leftovers, find_cached
from app.application.job_worker import JobWorker
from app.application.moment_ports import MomentRepository
from app.application.moment_use_cases import clip_extras
from app.application.preview_ports import ClipSettingsRepository
from app.application.source_ports import SourceRepository
from app.application.style_ports import StyleRepository
from app.domain.bad_words import mask_lines
from app.domain.captions import CaptionLine, Captions, video_key
from app.domain.clip_settings import clips_of, whole_seconds
from app.domain.clip_style import ClipStyle
from app.domain.disk_estimate import DiskEstimate, estimate_job, find_shortage
from app.domain.download_plan import cache_key, choose_download_mode
from app.domain.job import (
    ClipJob,
    ClipStatus,
    Job,
    JobError,
    JobErrorCode,
    JobStatus,
    ProgressEvent,
    job_percent,
)
from app.domain.source import SourceKind

# The best video height yt-dlp is asked for.
_MAX_HEIGHT = 1080


def snapshot_event(job: Job) -> ProgressEvent:
    """A progress event built from the stored state (sent first on a new stream)."""
    finished = sum(1 for clip in job.clips if clip.status.is_made)
    running = next((clip for clip in job.clips if clip.status is ClipStatus.RUNNING), None)
    percent = (
        100.0
        if job.status is JobStatus.DONE
        else job_percent(finished, len(job.clips), running.progress if running else 0.0, None)
    )
    return ProgressEvent(
        job_id=job.id,
        status=job.status,
        step=running.step if running else job.step,
        clip_index=running.position if running else None,
        clip_count=len(job.clips),
        percent=round(percent, 1),
        step_percent=None,
    )


class StartJob:
    """Create a job from the current video, clip settings, style and captions, if there is room."""

    def __init__(
        self,
        sources: SourceRepository,
        settings: ClipSettingsRepository,
        jobs: JobRepository,
        app_settings: AppSettingsRepository,
        disk: DiskSpace,
        folders: JobFolders,
        worker: JobWorker,
        styles: StyleRepository,
        captions: CaptionRepository,
        caption_job: CaptionService,
        moments: MomentRepository,
    ) -> None:
        """Wire the stores, the disk check, the folders, the worker and the caption job."""
        self._sources = sources
        self._settings = settings
        self._jobs = jobs
        self._app_settings = app_settings
        self._disk = disk
        self._folders = folders
        self._worker = worker
        self._styles = styles
        self._captions = captions
        self._caption_job = caption_job
        self._moments = moments

    def execute(self, expected_source_id: str | None = None) -> Job:
        """Validate, estimate disk space, store the job and hand it to the worker.

        Args:
            expected_source_id: the video the person was looking at. Another tab may have chosen
                a different one since; the job must not silently be made from that.

        Raises:
            JobError: `NO_SOURCE`, `NO_SETTINGS`, `JOB_RUNNING`, `CAPTIONS_RUNNING` or
                `NOT_ENOUGH_SPACE`.
        """
        with self._worker.admission:
            return self._create(expected_source_id)

    def _create(self, expected_source_id: str | None) -> Job:
        """`execute` while holding the admission lock."""
        source = self._sources.current()
        if source is None or not source.is_clippable or not source.duration_seconds:
            raise JobError(JobErrorCode.NO_SOURCE)
        if expected_source_id is not None and source.id != expected_source_id:
            raise JobError(JobErrorCode.NO_SOURCE, "The video changed.")
        settings = self._settings.current()
        if settings is None or settings.source_id != source.id:
            raise JobError(JobErrorCode.NO_SETTINGS)
        if self._jobs.active():
            raise JobError(JobErrorCode.JOB_RUNNING)
        total = whole_seconds(source.duration_seconds)
        ranges = clips_of(settings, total)
        if not ranges:
            raise JobError(JobErrorCode.NO_SETTINGS, "No clips are chosen.")
        style = self._styles.current(source.id) or ClipStyle()
        session = self._captions.current()
        if session is not None and session.status.is_active:
            if belongs_to(session, source) and style.captions.is_on:
                raise JobError(JobErrorCode.CAPTIONS_RUNNING)
            # Captions nobody is waiting for any more must not hold up the clips.
            self._caption_job.cancel()
        # Outdated captions do not fit these clips, so such a job is made without words.
        words = usable_captions(session, source, ranges) if style.captions.is_on else None
        keep = self._app_settings.keep_downloads()
        key = cache_key(source.youtube_video_id, source.url or "")
        cached = (
            source.kind is SourceKind.LINK and find_cached(self._folders.cache, key) is not None
        )
        mode = choose_download_mode(
            ranges,
            total,
            is_local_file=source.kind is SourceKind.FILE,
            keep_downloads=keep,
            cached=cached,
        )
        heights = [h for h in source.available_heights if h <= _MAX_HEIGHT]
        estimate = estimate_job(ranges, total, mode, max(heights) if heights else None)
        self._check_space(estimate)
        extras = clip_extras(
            settings, style, self._moments.current(), video_key(source), len(ranges)
        )
        job_id = uuid.uuid4().hex
        job = Job(
            id=job_id,
            source=source,
            settings=settings,
            download_mode=mode,
            keep_downloads=keep,
            style=style,
            created_at=datetime.now(UTC).isoformat(),
            clips=[
                ClipJob(
                    id=uuid.uuid4().hex,
                    job_id=job_id,
                    position=number,
                    clip=clip,
                    captions=self._visible(words, number) if words else (),
                    hook_text=extras[number - 1][0],
                    cold_open=extras[number - 1][1],
                )
                for number, clip in enumerate(ranges, start=1)
            ],
        )
        self._jobs.create(job)
        self._worker.enqueue(job.id)
        return job

    def _visible(self, words: Captions, number: int) -> tuple[CaptionLine, ...]:
        """The lines of a clip as burned in: offensive words masked unless shown on purpose."""
        lines = words.lines_of(number)
        if not self._app_settings.hide_bad_words():
            return lines
        return mask_lines(lines, words.unmasked_of(number))

    def _check_space(self, estimate: DiskEstimate) -> None:
        """Refuse the job when the drives are too full."""
        for folder in (self._folders.temp, self._folders.output):
            folder.mkdir(parents=True, exist_ok=True)
        shortage = find_shortage(
            estimate,
            free_download=self._disk.free_bytes(self._folders.temp),
            free_output=self._disk.free_bytes(self._folders.output),
            same_drive=self._disk.same_drive(self._folders.temp, self._folders.output),
        )
        if shortage is not None:
            raise JobError(
                JobErrorCode.NOT_ENOUGH_SPACE, f"needed={shortage[0]};free={shortage[1]}"
            )


class GetJob:
    """Read a job (with its clips) or the latest one."""

    def __init__(self, jobs: JobRepository) -> None:
        """Wire the job store."""
        self._jobs = jobs

    def by_id(self, job_id: str) -> Job:
        """Return the job.

        Raises:
            JobError: `NOT_FOUND`.
        """
        job = self._jobs.get(job_id)
        if job is None:
            raise JobError(JobErrorCode.NOT_FOUND, job_id)
        return job

    def latest(self) -> Job | None:
        """Return the most recent job, or `None`."""
        return self._jobs.latest()


class CancelJob:
    """Stop a job: the running step is killed, unfinished clips are cancelled."""

    def __init__(self, jobs: JobRepository, worker: JobWorker, publisher: EventPublisher) -> None:
        """Wire the store, the worker and the progress stream."""
        self._jobs = jobs
        self._worker = worker
        self._publisher = publisher

    def execute(self, job_id: str) -> Job:
        """Cancel the job. A running job is stopped by the worker; a waiting one is marked here.

        Raises:
            JobError: `NOT_FOUND`.
        """
        job = GetJob(self._jobs).by_id(job_id)
        if not job.status.is_active:
            return job
        if self._worker.cancel(job_id):
            return job
        for clip in job.clips:
            if clip.status in (ClipStatus.QUEUED, ClipStatus.RUNNING):
                clip.status = ClipStatus.CANCELLED
                self._jobs.save_clip(clip)
        self._jobs.set_job_state(job_id, JobStatus.CANCELLED, None, None)
        job.status = JobStatus.CANCELLED
        self._publisher.publish(snapshot_event(job))
        return job


class ResumeJobs:
    """After a restart: clean up leftovers and queue the jobs that were not finished."""

    def __init__(self, jobs: JobRepository, worker: JobWorker, folders: JobFolders) -> None:
        """Wire the store, the worker and the folders."""
        self._jobs = jobs
        self._worker = worker
        self._folders = folders

    def execute(self) -> int:
        """Delete half-written files, reset clips that were in progress and queue the jobs.

        Returns how many jobs were queued. Finished clips stay finished and are skipped.
        """
        cleanup_leftovers(self._folders)
        queued = 0
        for job in self._jobs.active():
            for clip in job.clips:
                if clip.status is ClipStatus.RUNNING:
                    clip.status = ClipStatus.QUEUED
                    clip.progress = 0.0
                    clip.step = None
                    self._jobs.save_clip(clip)
            self._jobs.set_job_state(job.id, JobStatus.QUEUED, None, None)
            self._worker.enqueue(job.id)
            queued += 1
        return queued
