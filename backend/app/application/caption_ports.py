"""Interfaces (ports) of the captions; infrastructure provides the real ones."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.application.job_ports import CancelToken, ProgressCallback
from app.domain.caption_job import CaptionSession
from app.domain.caption_settings import CaptionLanguage
from app.domain.captions import CaptionWord


class CaptionRepository(Protocol):
    """Stores the captions of the current video (SQLite is the truth)."""

    def current(self) -> CaptionSession | None:
        """The stored session, or `None`."""

    def save(self, session: CaptionSession) -> None:
        """Replace the stored session."""


class SpeechModel(Protocol):
    """The speech-to-text model on this PC."""

    def is_ready(self) -> bool:
        """True when nothing has to be downloaded."""

    def ensure(self, on_progress: ProgressCallback, cancel: CancelToken) -> Path:
        """Download the model once if needed and return its folder.

        Raises:
            StepFailedError: `no_internet` or `model_download_failed`.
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


class Transcriber(Protocol):
    """Speech to text with word times."""

    def transcribe(
        self,
        audio: Path,
        model: Path,
        language: CaptionLanguage,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> list[CaptionWord]:
        """The words spoken in `audio`, with times from its start.

        Raises:
            StepFailedError: `transcription_failed`.
            Cancelled: when stopped.
        """
