"""Jobs and their clips: states, steps, progress math and the progress throttle.

Pure Python. SQLite (the job table) is the truth for state; these are the shapes and rules.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.captions import CaptionLine
from app.domain.clip_settings import ClipRange, ClipSettings
from app.domain.clip_style import ClipStyle
from app.domain.download_plan import DownloadMode
from app.domain.source import Source


class JobStatus(StrEnum):
    """Where a job is in its life."""

    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_active(self) -> bool:
        """True while the job still has work to do (so it resumes after a restart)."""
        return self in (JobStatus.QUEUED, JobStatus.RUNNING)


class ClipStatus(StrEnum):
    """Where one clip is."""

    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"
    DELETED = "deleted"

    @property
    def is_made(self) -> bool:
        """True when the clip was made (a deleted clip was made too and must not be made again)."""
        return self in (ClipStatus.DONE, ClipStatus.DELETED)


class JobStep(StrEnum):
    """What the job is doing right now."""

    DOWNLOADING = "downloading"
    FINDING_SPEAKER = "finding_speaker"
    CREATING = "creating"


class JobErrorCode(StrEnum):
    """Why a job could not start. The frontend maps each code to a friendly message."""

    NO_SOURCE = "no_source"
    NO_SETTINGS = "no_settings"
    JOB_RUNNING = "job_running"
    CAPTIONS_RUNNING = "captions_running"
    NOT_ENOUGH_SPACE = "not_enough_space"
    NOT_FOUND = "job_not_found"
    CLIP_NOT_FOUND = "clip_not_found"
    CLIP_NOT_READY = "clip_not_ready"
    NOTHING_TO_RETRY = "nothing_to_retry"
    # Files or tools cannot be changed while clips or captions are being made.
    BUSY = "busy"


class JobError(Exception):
    """A job problem with a stable code; `detail` is technical (for example `needed=1;free=2`)."""

    def __init__(self, code: JobErrorCode, detail: str = "") -> None:
        """Store the code and the technical detail."""
        super().__init__(detail or code.value)
        self.code = code
        self.detail = detail


@dataclass(slots=True)
class ClipJob:
    """One clip of a job. `position` starts at 1."""

    id: str
    job_id: str
    position: int
    clip: ClipRange
    status: ClipStatus = ClipStatus.QUEUED
    step: JobStep | None = None
    progress: float = 0.0
    output_path: str | None = None
    error: str | None = None
    # The words burned into this clip, copied from the caption editor when the job was created.
    captions: tuple[CaptionLine, ...] = ()
    # For a clip made from a moment: its own hook line, and the part of the video played first.
    hook_text: str = ""
    cold_open: ClipRange | None = None


@dataclass(slots=True)
class Job:
    """A request to make the clips of one source with one set of settings and one style."""

    id: str
    source: Source
    settings: ClipSettings
    download_mode: DownloadMode
    keep_downloads: bool
    status: JobStatus = JobStatus.QUEUED
    step: JobStep | None = None
    error: str | None = None
    created_at: str = ""
    clips: list[ClipJob] = field(default_factory=list)
    style: ClipStyle = field(default_factory=ClipStyle)


@dataclass(frozen=True, slots=True)
class ProgressEvent:
    """What the progress stream sends. `percent` is the whole job, 0..100."""

    job_id: str
    status: JobStatus
    step: JobStep | None
    clip_index: int | None
    clip_count: int
    percent: float
    step_percent: float | None


# Share of one clip's progress used by each step (the sums are 1 for the steps a clip uses).
_STEP_WEIGHTS_WITH_SPEAKER = {
    JobStep.DOWNLOADING: 0.3,
    JobStep.FINDING_SPEAKER: 0.2,
    JobStep.CREATING: 0.5,
}
_STEP_WEIGHTS_WITHOUT_SPEAKER = {JobStep.DOWNLOADING: 0.3, JobStep.CREATING: 0.7}
_STEP_ORDER = (JobStep.DOWNLOADING, JobStep.FINDING_SPEAKER, JobStep.CREATING)
# When the whole video is downloaded first, that download is this share of the job.
FULL_DOWNLOAD_SHARE = 0.4


def clip_fraction(step: JobStep, step_fraction: float, uses_speaker: bool) -> float:
    """Progress of one clip (0..1) while `step` is `step_fraction` done."""
    weights = _STEP_WEIGHTS_WITH_SPEAKER if uses_speaker else _STEP_WEIGHTS_WITHOUT_SPEAKER
    done = sum(weights.get(earlier, 0.0) for earlier in _STEP_ORDER[: _STEP_ORDER.index(step)])
    return min(1.0, done + weights.get(step, 0.0) * min(max(step_fraction, 0.0), 1.0))


def job_percent(
    finished_clips: int,
    clip_count: int,
    current_clip_fraction: float,
    prepared_fraction: float | None,
) -> float:
    """Progress of the whole job as a percentage.

    `prepared_fraction` is how far the up-front full download is (`None` when there is none);
    that download uses `FULL_DOWNLOAD_SHARE` of the bar, the clips share the rest.
    """
    if clip_count <= 0:
        return 0.0
    clips = (finished_clips + current_clip_fraction) / clip_count
    if prepared_fraction is None:
        return 100 * clips
    prepared = min(max(prepared_fraction, 0.0), 1.0)
    return 100 * (FULL_DOWNLOAD_SHARE * prepared + (1 - FULL_DOWNLOAD_SHARE) * clips)


class ProgressThrottle:
    """Lets at most about two updates per second through, but never swallows a change of state.

    A different `key` (a new step or clip) and `force` (the end) always pass; plain percentage
    ticks of the same step pass at most once per `min_interval` seconds.
    """

    def __init__(
        self, min_interval: float = 0.5, clock: Callable[[], float] = time.monotonic
    ) -> None:
        """Set the shortest time between two ticks and the clock (replaced in tests)."""
        self._min_interval = min_interval
        self._clock = clock
        self._last_key: str | None = None
        self._last_time = 0.0

    def allow(self, key: str, *, force: bool = False) -> bool:
        """True when an update with this `key` may be sent now."""
        now = self._clock()
        if force or key != self._last_key or now - self._last_time >= self._min_interval:
            self._last_key = key
            self._last_time = now
            return True
        return False
