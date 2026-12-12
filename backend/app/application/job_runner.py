"""Runs one job: prepares the media, then makes the clips one after another."""

from __future__ import annotations

import errno
import logging
import shutil
from pathlib import Path

from app.application.clip_pipeline import ClipContext, ClipPipeline
from app.application.job_ports import (
    Cancelled,
    CancelToken,
    EventPublisher,
    JobFolders,
    JobRepository,
    MediaDownloader,
    ProgressCallback,
    StepFailedError,
)
from app.application.thumbnail_ports import ClipThumbnailer, FrameSource
from app.domain.clip_settings import OutputMode
from app.domain.disk_estimate import says_disk_full
from app.domain.download_plan import DownloadMode, cache_key, is_finished_download
from app.domain.job import (
    ClipJob,
    ClipStatus,
    Job,
    JobStatus,
    JobStep,
    ProgressEvent,
    ProgressThrottle,
    clip_fraction,
    job_percent,
)

logger = logging.getLogger(__name__)

# A clip that is still being written: `<title>_clip<n>.mp4.part`.
PART_CLIP_PATTERN = "*_clip*.mp4.part"


def unexpected_failure(error: Exception) -> StepFailedError:
    """The failure to record for an error no step foresaw; a full drive is named as such."""
    full = (isinstance(error, OSError) and error.errno == errno.ENOSPC) or says_disk_full(
        str(error)
    )
    return StepFailedError("disk_full" if full else "unexpected", str(error))


def find_cached(cache_dir: Path, key: str) -> Path | None:
    """The kept full download of a video, if there is one (partial files do not count)."""
    if not cache_dir.is_dir():
        return None
    for path in sorted(cache_dir.glob(f"{key}.*")):
        if is_finished_download(path.name, key) and path.is_file():
            return path
    return None


def cleanup_leftovers(folders: JobFolders) -> None:
    """Delete what a crash may have left: the temp folder, half clips and half downloads.

    Finished clips and the kept downloads are never touched.
    """
    if folders.temp.is_dir():
        for path in folders.temp.iterdir():
            delete_path(path)
    if folders.output.is_dir():
        # Only the app's own half clips: the chosen folder may hold other programs' files.
        for path in folders.output.glob(PART_CLIP_PATTERN):
            delete_path(path)
    if folders.cache.is_dir():
        for path in folders.cache.iterdir():
            # A cache key has no dot, so a finished download is named exactly `<key>.<extension>`.
            if not is_finished_download(path.name, path.name.split(".", 1)[0]):
                delete_path(path)


def delete_path(path: Path) -> None:
    """Remove a file or folder, ignoring one that is already gone or still locked."""
    try:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not delete %s", path, exc_info=True)


class _RunState:
    """Progress bookkeeping of one running job."""

    def __init__(self, job: Job, cancel: CancelToken, throttle: ProgressThrottle) -> None:
        """Start with no clip finished and no up-front download."""
        self.job = job
        self.cancel = cancel
        self.throttle = throttle
        self.finished = sum(1 for clip in job.clips if clip.status.is_made)
        self.prepared: float | None = None
        self.uses_speaker = job.settings.output_mode is OutputMode.FOLLOW_PERSON


class JobRunner:
    """Makes the clips of a job. One instance is used by the single worker thread."""

    def __init__(
        self,
        jobs: JobRepository,
        downloader: MediaDownloader,
        pipeline: ClipPipeline,
        folders: JobFolders,
        publisher: EventPublisher,
        thumbnailer: ClipThumbnailer | None = None,
    ) -> None:
        """Wire the stores, yt-dlp, the clip steps, the folders and the progress stream."""
        self._thumbnailer = thumbnailer
        self._jobs = jobs
        self._downloader = downloader
        self._pipeline = pipeline
        self._folders = folders
        self._publisher = publisher

    def run(self, job_id: str, cancel: CancelToken) -> None:
        """Run the job until it is done, failed or cancelled; finished clips are skipped.

        When the app closes (`cancel.interrupted`) the job stays queued and continues at the next
        start.
        """
        job = self._jobs.get(job_id)
        if job is None or not job.status.is_active:
            return
        state = _RunState(job, cancel, ProgressThrottle())
        self._set_job(job, JobStatus.RUNNING, None, None)
        try:
            full_media = self._prepare_media(state)
            for clip in job.clips:
                if clip.status.is_made:
                    continue
                cancel.raise_if_cancelled()
                self._run_clip(state, clip, full_media)
            self._finish(state)
        except Cancelled:
            self._stopped(state)
        except StepFailedError as error:
            if cancel.cancelled:
                self._stopped(state)
            else:
                logger.warning("Job %s failed while preparing: %s", job.id, error.detail)
                self._fail_all(state, error)
        except Exception as error:
            if cancel.cancelled:
                self._stopped(state)
            else:
                logger.exception("Job %s crashed", job.id)
                self._fail_all(state, unexpected_failure(error))
        finally:
            # An up-front download that is not kept lives in the temp folder: removed here too.
            cleanup_job_temp(self._folders, job.id)

    # -- media ----------------------------------------------------------------------------

    def _prepare_media(self, state: _RunState) -> Path | None:
        """Return the whole video when it is (or becomes) available.

        Section downloads return `None`: each clip then downloads its own section.
        """
        job = state.job
        source = job.source
        if job.download_mode is DownloadMode.LOCAL_FILE and source.file_path:
            return Path(source.file_path)
        if job.download_mode is DownloadMode.SECTIONS or not source.url:
            return None
        key = cache_key(source.youtube_video_id, source.url)
        cached = find_cached(self._folders.cache, key)
        if cached is not None:
            return cached
        keep = job.keep_downloads
        folder = self._folders.cache if keep else self._folders.temp
        folder.mkdir(parents=True, exist_ok=True)
        stem = folder / (key if keep else f"{job.id}_full")
        state.prepared = 0.0

        def on_progress(fraction: float | None) -> None:
            """Remember and publish how far the full download is."""
            state.prepared = fraction if fraction is not None else state.prepared
            self._emit(state, None, JobStep.DOWNLOADING, fraction)

        self._set_job(job, JobStatus.RUNNING, JobStep.DOWNLOADING, None)
        self._emit(state, None, JobStep.DOWNLOADING, 0.0, force=True)
        path = self._downloader.download_full(source.url, stem, on_progress, state.cancel)
        state.prepared = 1.0
        return path

    # -- clips ----------------------------------------------------------------------------

    def _run_clip(self, state: _RunState, clip: ClipJob, full_media: Path | None) -> None:
        """Run the pipeline for one clip; a failing clip does not stop the others."""
        context = ClipContext(state.job, clip, self._folders, full_media)
        clip.status = ClipStatus.RUNNING
        clip.progress = 0.0
        clip.error = None
        try:
            for step in self._pipeline.steps_for(context):
                state.cancel.raise_if_cancelled()
                clip.step = step.step
                self._jobs.save_clip(clip)
                self._emit(state, clip, step.step, 0.0, force=True)
                step.run(context, self._progress_for(state, clip, step.step), state.cancel)
            clip.status = ClipStatus.DONE
            clip.progress = 1.0
            clip.step = None
            clip.output_path = str(context.output_path) if context.output_path else None
            state.finished += 1
            self._jobs.save_clip(clip)
            self._make_thumbnail(state, clip, context)
            self._emit(state, clip, None, None, force=True)
        except Cancelled:
            raise
        except StepFailedError as error:
            # A step that broke because it was being stopped has not failed.
            state.cancel.raise_if_cancelled()
            logger.warning("Clip %s failed: %s %s", clip.position, error.code, error.detail)
            self._mark_failed(state, clip, error)
        except Exception as error:
            state.cancel.raise_if_cancelled()
            logger.exception("Clip %s crashed", clip.position)
            self._mark_failed(state, clip, unexpected_failure(error))
        finally:
            for path in context.temp_files:
                delete_path(path)

    def _make_thumbnail(self, state: _RunState, clip: ClipJob, context: ClipContext) -> None:
        """While the source media is still here, pick frames from it (without captions)."""
        if self._thumbnailer is None or context.request is None or context.output_path is None:
            return
        source = FrameSource(context.request)
        self._thumbnailer(state.job, clip, source, context.output_path, state.cancel)

    def _mark_failed(self, state: _RunState, clip: ClipJob, error: StepFailedError) -> None:
        """Record why a clip failed and tell the listeners."""
        clip.status = ClipStatus.FAILED
        clip.error = error.code
        self._jobs.save_clip(clip)
        self._emit(state, clip, clip.step, None, force=True)

    def _progress_for(self, state: _RunState, clip: ClipJob, step: JobStep) -> ProgressCallback:
        """A callback the step calls with its own 0..1 progress."""

        def report(fraction: float | None) -> None:
            """Publish the progress of this step."""
            self._emit(state, clip, step, fraction)

        return report

    # -- ending ---------------------------------------------------------------------------

    def _finish(self, state: _RunState) -> None:
        """Done when at least one clip was made; failed when none was."""
        job = state.job
        any_done = any(clip.status.is_made for clip in job.clips)
        status = JobStatus.DONE if any_done else JobStatus.FAILED
        self._set_job(job, status, None, None if any_done else "all_clips_failed")
        self._emit(state, None, None, None, force=True)

    def _stopped(self, state: _RunState) -> None:
        """The job was stopped: either by the person (final) or by the app closing (resumable)."""
        if state.cancel.interrupted:
            self._suspend(state)
        else:
            self._cancel(state)

    def _suspend(self, state: _RunState) -> None:
        """Put the job back in the queue; the clip in progress starts again next time.

        Nothing is published: the listeners are going away with the app.
        """
        job = state.job
        for clip in job.clips:
            if clip.status is ClipStatus.RUNNING:
                clip.status = ClipStatus.QUEUED
                clip.progress = 0.0
                clip.step = None
                self._jobs.save_clip(clip)
        self._set_job(job, JobStatus.QUEUED, None, None)

    def _cancel(self, state: _RunState) -> None:
        """Stop: unfinished clips become cancelled, finished ones are kept."""
        job = state.job
        for clip in job.clips:
            if clip.status in (ClipStatus.QUEUED, ClipStatus.RUNNING):
                clip.status = ClipStatus.CANCELLED
                clip.step = None
                self._jobs.save_clip(clip)
        self._set_job(job, JobStatus.CANCELLED, None, None)
        self._emit(state, None, None, None, force=True)

    def _fail_all(self, state: _RunState, error: StepFailedError) -> None:
        """The media could not be prepared: every unfinished clip fails with the same reason."""
        job = state.job
        for clip in job.clips:
            if not clip.status.is_made:
                clip.status = ClipStatus.FAILED
                clip.step = None
                clip.error = error.code
                self._jobs.save_clip(clip)
        self._set_job(job, JobStatus.FAILED, None, error.code)
        self._emit(state, None, None, None, force=True)

    def _set_job(
        self, job: Job, status: JobStatus, step: JobStep | None, error: str | None
    ) -> None:
        """Change and store the job's state."""
        job.status, job.step, job.error = status, step, error
        self._jobs.set_job_state(job.id, status, step, error)

    # -- events ---------------------------------------------------------------------------

    def _emit(
        self,
        state: _RunState,
        clip: ClipJob | None,
        step: JobStep | None,
        fraction: float | None,
        *,
        force: bool = False,
    ) -> None:
        """Send a progress event; ticks inside one step are throttled to ~2 per second."""
        job = state.job
        if clip is not None and step is not None and fraction is not None:
            clip.progress = clip_fraction(step, fraction, state.uses_speaker)
        current = clip.progress if clip is not None and clip.status is ClipStatus.RUNNING else 0.0
        done = job.status in (JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELLED)
        percent = (
            100.0
            if job.status is JobStatus.DONE
            else job_percent(state.finished, len(job.clips), current, state.prepared)
        )
        key = f"{clip.position if clip else 0}:{step.value if step else 'end'}:{job.status.value}"
        if not state.throttle.allow(key, force=force or done):
            return
        self._publisher.publish(
            ProgressEvent(
                job_id=job.id,
                status=job.status,
                step=step,
                clip_index=clip.position if clip else None,
                clip_count=len(job.clips),
                percent=round(percent, 1),
                step_percent=None if fraction is None else round(fraction * 100, 1),
            )
        )


def cleanup_job_temp(folders: JobFolders, job_id: str) -> None:
    """Delete the temporary files of a job (its clip downloads and its up-front download)."""
    if folders.temp.is_dir():
        for path in folders.temp.glob(f"{job_id}_*"):
            delete_path(path)
