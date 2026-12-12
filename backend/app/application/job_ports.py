"""Interfaces (ports) of the processing engine; infrastructure provides the real ones."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from app.domain.caption_settings import CaptionLanguage
from app.domain.captions import CaptionLine
from app.domain.clip_settings import OutputMode
from app.domain.clip_style import ClipStyle
from app.domain.crop_path import CropPath, SubjectSample
from app.domain.job import ClipJob, Job, JobStatus, JobStep, ProgressEvent
from app.domain.part_numbering import PartNumbering
from app.domain.storage import (
    CACHE_NAME,
    MODELS_NAME,
    MOMENTS_NAME,
    SHORTS_NAME,
    TEMP_NAME,
    THUMBNAILS_NAME,
)

# Called with how far a step is, 0..1, or `None` when it cannot tell.
ProgressCallback = Callable[[float | None], None]


class Cancelled(Exception):
    """The job must stop now (cancelled by the person, or the app is closing); steps clean up."""


class CancelToken:
    """A flag that can be set from any thread and that wakes up whoever is waiting.

    Running processes register a callback (to kill themselves), so cancelling does not wait for
    the next progress line.
    """

    def __init__(self) -> None:
        """Start un-cancelled."""
        self._event = threading.Event()
        self._interrupted = False
        self._lock = threading.Lock()
        self._callbacks: list[Callable[[], None]] = []

    @property
    def cancelled(self) -> bool:
        """True once `cancel()` was called."""
        return self._event.is_set()

    @property
    def interrupted(self) -> bool:
        """True when the work stops because the app is closing, so it must continue later."""
        return self._interrupted

    def cancel(self) -> None:
        """The person cancelled: mark as cancelled and run the registered callbacks once."""
        self._stop(interrupted=False)

    def interrupt(self) -> None:
        """The app is closing: stop the work the same way, but without cancelling the job."""
        self._stop(interrupted=True)

    def _stop(self, *, interrupted: bool) -> None:
        """Set the flag and run the callbacks; the first reason to stop is the one that counts."""
        with self._lock:
            if not self._event.is_set():
                self._interrupted = interrupted
            self._event.set()
            callbacks, self._callbacks = self._callbacks, []
        for callback in callbacks:
            callback()

    def on_cancel(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Run `callback` when cancelled (at once if already cancelled); return an un-register."""
        with self._lock:
            if not self._event.is_set():
                self._callbacks.append(callback)
                return lambda: self._remove(callback)
        callback()
        return lambda: None

    def _remove(self, callback: Callable[[], None]) -> None:
        """Forget a callback (its process has finished)."""
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

    def raise_if_cancelled(self) -> None:
        """Stop the current step when the job was cancelled or the app is closing."""
        if self.cancelled:
            raise Cancelled


class StepFailedError(Exception):
    """One step of one clip failed. `code` is stable, `detail` the technical message."""

    def __init__(self, code: str, detail: str = "") -> None:
        """Store the code and the technical detail."""
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class ColdOpen:
    """A few seconds of a media file that are played before the clip."""

    path: Path
    start_offset: float
    length: float


@dataclass(frozen=True, slots=True)
class RenderRequest:
    """Everything FFmpeg needs to cut and frame one clip."""

    input_path: Path
    output_path: Path
    start_offset: float
    length: float
    mode: OutputMode
    source_width: int
    source_height: int
    crop_path: CropPath | None
    position_offset: float
    style: ClipStyle = field(default_factory=ClipStyle)
    # The numbers the "Part 2 teaser" outro shows.
    numbering: PartNumbering = field(default_factory=lambda: PartNumbering(1, 1))
    has_audio: bool = True
    frame_rate: float | None = None
    # Size of the finished picture; `None` means the mode's full size.
    output_size: tuple[int, int] | None = None
    # A quick low quality encode, used for previews.
    draft: bool = False
    # The caption lines of this clip (times from its start); drawn when the style has captions on.
    captions: tuple[CaptionLine, ...] = ()
    # Played before the clip itself; `length` and `captions` already include it.
    cold_open: ColdOpen | None = None


class JobRepository(Protocol):
    """Stores jobs and their clips (SQLite is the truth)."""

    def create(self, job: Job) -> None:
        """Insert a new job with its clips."""

    def get(self, job_id: str) -> Job | None:
        """Return a job with its clips, or `None`."""

    def latest(self) -> Job | None:
        """Return the most recently created job, or `None`."""

    def recent(self, limit: int | None = None) -> list[Job]:
        """Return the newest jobs first; every job when `limit` is `None`."""

    def active(self) -> list[Job]:
        """Return the jobs that still have work to do, oldest first."""

    def created_since(self, moment: str) -> list[Job]:
        """Return the jobs created at or after `moment` (an ISO time in UTC), oldest first."""

    def set_job_state(
        self, job_id: str, status: JobStatus, step: JobStep | None, error: str | None
    ) -> None:
        """Update status, step and error of a job."""

    def save_clip(self, clip: ClipJob) -> None:
        """Update the state of one clip."""


class MediaDownloader(Protocol):
    """Downloads video with yt-dlp; never more than asked for."""

    def download_section(
        self,
        url: str,
        section: tuple[int, int],
        target_stem: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> Path:
        """Download seconds `section` of the video and return the file.

        Raises:
            StepFailedError: when the download fails.
            Cancelled: when the job was cancelled.
        """

    def download_audio_section(
        self,
        url: str,
        section: tuple[int, int],
        target_stem: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> Path:
        """Download only the sound of seconds `section` (same errors as `download_section`)."""

    def download_full(
        self,
        url: str,
        target_stem: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> Path:
        """Download the whole video and return the file (same errors as `download_section`)."""


class SubjectFinder(Protocol):
    """Finds the speaker's position in a clip."""

    def find(
        self,
        media: Path,
        start_offset: float,
        length: float,
        size: tuple[int, int],
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> list[SubjectSample]:
        """Sample the clip every ~400 ms and report where the speaker was."""


class ClipRenderer(Protocol):
    """Cuts and frames one clip with FFmpeg."""

    def render(
        self, request: RenderRequest, on_progress: ProgressCallback, cancel: CancelToken
    ) -> None:
        """Write the clip to `request.output_path`.

        Raises:
            StepFailedError: when FFmpeg fails.
            Cancelled: when the job was cancelled.
        """


class DiskSpace(Protocol):
    """Free space on the PC."""

    def free_bytes(self, folder: Path) -> int:
        """Free bytes on the drive that holds `folder`."""

    def same_drive(self, first: Path, second: Path) -> bool:
        """True when both folders are on the same drive."""


class AppSettingsRepository(Protocol):
    """Settings of the whole app (not of one video)."""

    def keep_downloads(self) -> bool:
        """Whether full downloads are kept ("Keep downloaded videos"); off by default."""

    def set_keep_downloads(self, value: bool) -> None:
        """Change "Keep downloaded videos"."""

    def my_language(self) -> CaptionLanguage:
        """The language Find moments and captions start with ("My videos are usually in")."""

    def set_my_language(self, value: CaptionLanguage) -> None:
        """Change "My videos are usually in"."""

    def hide_bad_words(self) -> bool:
        """Whether offensive words are masked in captions; on by default."""

    def set_hide_bad_words(self, value: bool) -> None:
        """Change "Hide bad words in captions"."""


class EventPublisher(Protocol):
    """Sends progress to whoever listens (the SSE streams)."""

    def publish(self, event: ProgressEvent) -> None:
        """Deliver one progress event."""


@dataclass(slots=True)
class JobFolders:
    """Where the app keeps its files right now.

    The Settings panel can change both folders while the app runs, so everybody reads the paths
    from here at the moment of use instead of keeping a copy.
    """

    # Models, kept downloads, temporary files and thumbnails live inside the work folder.
    work: Path
    # Where new clips are written.
    output: Path
    # Clips folders used before: their clips can still be played and deleted.
    earlier_outputs: tuple[Path, ...] = ()

    @property
    def temp(self) -> Path:
        """Partial downloads and other scratch files."""
        return self.work / TEMP_NAME

    @property
    def cache(self) -> Path:
        """Full downloads kept by "Keep downloaded videos"."""
        return self.work / CACHE_NAME

    @property
    def models(self) -> Path:
        """Downloaded model files."""
        return self.work / MODELS_NAME

    @property
    def moments(self) -> Path:
        """The sound of videos while they are searched for moments."""
        return self.work / MOMENTS_NAME

    @property
    def thumbnails(self) -> Path:
        """Small pictures of videos and clips."""
        return self.work / THUMBNAILS_NAME

    @property
    def shorts_frames(self) -> Path:
        """The candidate frames of Shorts thumbnails, one folder per clip."""
        return self.work / SHORTS_NAME

    def create(self) -> None:
        """Make the folders of the work folder."""
        for folder in (self.temp, self.cache, self.models):
            folder.mkdir(parents=True, exist_ok=True)

    def is_clip_location(self, path: Path) -> bool:
        """True when `path` lies in a folder this app has written clips into."""
        resolved = path.resolve()
        return any(
            resolved.is_relative_to(folder.resolve())
            for folder in (self.output, *self.earlier_outputs)
        )


class FolderOpener(Protocol):
    """Shows a folder (or a file inside it) in the system file manager."""

    def open(self, folder: Path, select: Path | None = None) -> None:
        """Open `folder`; when `select` is given, highlight that file."""


class ThumbnailMaker(Protocol):
    """Makes (and remembers) a small picture of a finished clip."""

    def thumbnail(
        self, key: str, video: Path, duration: float, first_fraction: float = 0.5
    ) -> Path | None:
        """Return the picture of `video` (a frame that is not almost black), or `None`.

        `duration` is the video length in seconds; `first_fraction` is the preferred moment.
        """

    def forget(self, key: str) -> None:
        """Delete the remembered picture."""
