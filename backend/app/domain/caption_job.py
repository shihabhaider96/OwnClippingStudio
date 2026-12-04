"""The captions of the current video and the job that writes them. Pure Python."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.captions import Captions
from app.domain.clip_settings import ClipRange
from app.domain.source import Source


class CaptionStatus(StrEnum):
    """Where the writing of captions is."""

    # Nothing was written yet, or the person types the captions.
    IDLE = "idle"
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_active(self) -> bool:
        """True while there is work left (so it continues after a restart)."""
        return self in (CaptionStatus.QUEUED, CaptionStatus.RUNNING)


class CaptionStage(StrEnum):
    """What a running caption job is doing."""

    # Behind a clip job or a preview (one heavy job at a time).
    WAITING = "waiting"
    DOWNLOADING_MODEL = "downloading_model"
    GETTING_AUDIO = "getting_audio"
    TRANSCRIBING = "transcribing"


class CaptionErrorCode(StrEnum):
    """Why a caption request was refused. The frontend maps each code to a friendly message."""

    NO_SOURCE = "no_source"
    NO_SETTINGS = "no_settings"
    JOB_RUNNING = "captions_running"
    OUTDATED = "captions_outdated"
    CLIP_NOT_FOUND = "clip_not_found"


class CaptionError(Exception):
    """A caption problem with a stable code and a technical detail."""

    def __init__(self, code: CaptionErrorCode, detail: str = "") -> None:
        """Store the code and the technical detail."""
        super().__init__(detail or code.value)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class CaptionSession:
    """The stored captions with everything needed to (continue to) write them."""

    source: Source
    ranges: tuple[ClipRange, ...]
    captions: Captions
    language: CaptionLanguage = CaptionLanguage.AUTO
    status: CaptionStatus = CaptionStatus.IDLE
    # Stable code of why writing failed.
    error: str | None = None
    # Grows with every change of the lines, so the preview knows when to be made again.
    revision: int = 0
    quality: CaptionQuality = CaptionQuality.FAST


@dataclass(frozen=True, slots=True)
class CaptionProgress:
    """How far the running caption job is; `percent` is the whole job, 0..100."""

    stage: CaptionStage
    clip_number: int
    clip_count: int
    percent: float
