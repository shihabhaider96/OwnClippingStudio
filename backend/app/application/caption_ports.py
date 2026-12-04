"""Interfaces (ports) of the captions; infrastructure provides the real ones."""

from __future__ import annotations

from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol

from app.application.job_ports import CancelToken, ProgressCallback
from app.domain.caption_job import CaptionSession
from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.captions import CaptionWord


class CaptionRepository(Protocol):
    """Stores the captions of the current video (SQLite is the truth)."""

    def current(self) -> CaptionSession | None:
        """The stored session, or `None`."""

    def save(self, session: CaptionSession) -> None:
        """Replace the stored session."""


class SpeechModel(Protocol):
    """The speech-to-text models on this PC, one per caption quality."""

    def is_ready(self, quality: CaptionQuality) -> bool:
        """True when nothing has to be downloaded for this quality."""

    def missing_bytes(self, quality: CaptionQuality) -> int:
        """How much still has to be downloaded for this quality (0 when it is ready)."""

    def ensure(
        self, quality: CaptionQuality, on_progress: ProgressCallback, cancel: CancelToken
    ) -> Path:
        """Download the model once if needed and return its folder.

        Raises:
            StepFailedError: `no_internet`, `disk_full` or `model_download_failed`.
            Cancelled: when stopped.
        """


class AudioExtractor(Protocol):
    """Cuts the sound of a clip out of a media file."""

    def extract(
        self, media: Path, start: float, length: float, target: Path, cancel: CancelToken
    ) -> None:
        """Write mono 16 kHz sound of `length` seconds from `start` to `target`.

        Raises:
            StepFailedError: `audio_failed` or `ffmpeg_missing`.
            Cancelled: when stopped.
        """


class SpeechSession(Protocol):
    """Speech to text with one model that stays loaded between sounds."""

    def transcribe(
        self, audio: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> list[CaptionWord]:
        """The words spoken in `audio`, with times from its start.

        Raises:
            StepFailedError: `transcription_failed`.
            Cancelled: when stopped.
        """


class Transcriber(Protocol):
    """Speech to text with word times."""

    def open(self, model: Path, language: CaptionLanguage) -> AbstractContextManager[SpeechSession]:
        """A session for one caption job.

        The model is loaded once, at the first sound; its memory is given back at the end.
        """
