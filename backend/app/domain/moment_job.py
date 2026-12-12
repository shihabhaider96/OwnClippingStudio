"""The search for moments of one video: its stored state, its progress and how long it takes.

Pure Python. The transcript is kept apart from the search, so a video is never transcribed twice.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.captions import CaptionWord
from app.domain.moment_signals import ReplaySegment, SoundSecond
from app.domain.moments import Candidate, Moment
from app.domain.source import Source


class MomentStatus(StrEnum):
    """Where the search is."""

    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_active(self) -> bool:
        """True while there is work left (so it continues after a restart)."""
        return self in (MomentStatus.QUEUED, MomentStatus.RUNNING)


class MomentStage(StrEnum):
    """What a running search is doing."""

    # Behind a clip job, captions or a preview (one heavy job at a time).
    WAITING = "waiting"
    DOWNLOADING_MODELS = "downloading_models"
    GETTING_AUDIO = "getting_audio"
    LISTENING = "listening"
    FINDING = "finding"
    CHECKING = "checking"


class MomentErrorCode(StrEnum):
    """Why a request about moments was refused. The frontend maps each code to a friendly line."""

    NO_SOURCE = "no_source"
    RUNNING = "moments_running"
    NOT_FOUND = "moment_not_found"
    # Models are missing and the person has not agreed to download them yet.
    CONSENT_NEEDED = "download_consent_needed"
    NOT_ENOUGH_SPACE = "not_enough_space"
    BAD_RANGE = "bad_moment_range"


class MomentError(Exception):
    """A problem with a stable code and a technical detail."""

    def __init__(self, code: MomentErrorCode, detail: str = "") -> None:
        """Store the code and the technical detail."""
        super().__init__(detail or code.value)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class TranscriptKey:
    """What a saved transcript belongs to."""

    video: str
    quality: CaptionQuality
    language: CaptionLanguage


@dataclass(frozen=True, slots=True)
class Transcript:
    """The words and the sound of a whole video, saved piece by piece."""

    key: TranscriptKey
    # Where each piece ends (seconds); empty until the recording was measured.
    cuts: tuple[float, ...] = ()
    pieces_done: int = 0
    # The language code the words are written in, once known.
    spoken: str | None = None
    words: tuple[CaptionWord, ...] = ()
    sound: tuple[SoundSecond, ...] = ()

    @property
    def is_complete(self) -> bool:
        """True when every piece was transcribed."""
        return bool(self.cuts) and self.pieces_done >= len(self.cuts)


@dataclass(frozen=True, slots=True)
class SearchWork:
    """What a search has worked out so far, saved after every step of the model."""

    replays: tuple[ReplaySegment, ...] | None = None
    # How many windows of the transcript were read, and what they proposed.
    windows_done: int = 0
    candidates: tuple[Candidate, ...] = ()
    # The candidates to check a second time (set once all windows were read),
    to_review: tuple[Candidate, ...] | None = None
    # how many were checked, and the moments that came out.
    reviewed: int = 0
    checked: tuple[Moment, ...] = ()


@dataclass(frozen=True, slots=True)
class MomentSession:
    """The search for the current video."""

    source: Source
    language: CaptionLanguage = CaptionLanguage.AUTO
    quality: CaptionQuality = CaptionQuality.FAST
    status: MomentStatus = MomentStatus.QUEUED
    error: str | None = None
    revision: int = 0
    work: SearchWork = field(default_factory=SearchWork)
    # The result: the shown moments, best first.
    moments: tuple[Moment, ...] = ()
    # "Show more moments": the score limit of the list is lowered.
    show_more: bool = False
    # 0 repeats the same answers; "Search again" asks for another variation.
    variation: int = 0


@dataclass(frozen=True, slots=True)
class MomentProgress:
    """How far a running search is. `percent` is the whole search, or the model download."""

    stage: MomentStage
    percent: float


# Where each stage begins and how much of the whole search it is.
_STAGE_SHARE: dict[MomentStage, tuple[float, float]] = {
    MomentStage.GETTING_AUDIO: (0.0, 0.08),
    MomentStage.LISTENING: (0.08, 0.47),
    MomentStage.FINDING: (0.55, 0.30),
    MomentStage.CHECKING: (0.85, 0.15),
}


def overall_percent(stage: MomentStage, fraction: float) -> float:
    """Progress of the whole search while `stage` is `fraction` (0..1) done."""
    start, share = _STAGE_SHARE.get(stage, (0.0, 1.0))
    return round((start + share * min(max(fraction, 0.0), 1.0)) * 100, 1)


@dataclass(frozen=True, slots=True)
class Rates:
    """Seconds of work per hour of video on this PC; measured after every search."""

    speech: float
    model: float


# Measured on the developer's PC (Intel i5-4570, Quadro P1000); processor figures are rough.
_SPEECH_ON_CARD = {CaptionQuality.FAST: 270.0, CaptionQuality.BETTER: 510.0}
_SPEECH_ON_PROCESSOR = {CaptionQuality.FAST: 900.0, CaptionQuality.BETTER: 2400.0}
# Urdu and Hindi are decoded more slowly.
_HARD_LANGUAGES = (CaptionLanguage.URDU, CaptionLanguage.HINDI)
_HARD_FACTOR = 1.8
_MODEL_ON_CARD = 900.0
_MODEL_ON_PROCESSOR = 3600.0
_AUDIO_DOWNLOAD_PER_HOUR = 150.0
_SOUND_PER_HOUR = 60.0
# Starting the programs and reading the video's details.
_FIXED_SECONDS = 40.0


def default_rates(quality: CaptionQuality, language: CaptionLanguage, on_card: bool) -> Rates:
    """The starting estimate before anything was measured."""
    speech = (_SPEECH_ON_CARD if on_card else _SPEECH_ON_PROCESSOR)[quality]
    if language in _HARD_LANGUAGES:
        speech *= _HARD_FACTOR
    return Rates(speech, _MODEL_ON_CARD if on_card else _MODEL_ON_PROCESSOR)


def estimate_seconds(
    duration: float, rates: Rates, *, needs_download: bool, has_transcript: bool
) -> int:
    """How long a search of a video of `duration` seconds is expected to take.

    `needs_download`: the sound has to be fetched from the internet. A saved transcript skips the
    sound and the listening. Downloading models is not included.
    """
    hours = duration / 3600
    total = _FIXED_SECONDS + hours * rates.model
    if not has_transcript:
        total += hours * (rates.speech + _SOUND_PER_HOUR)
        total += hours * _AUDIO_DOWNLOAD_PER_HOUR if needs_download else 0.0
    return round(total)
