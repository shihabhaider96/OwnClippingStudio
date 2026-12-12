"""Interfaces (ports) of "Find moments"; infrastructure provides the real ones."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.application.job_ports import CancelToken, ProgressCallback
from app.domain.captions import CaptionWord
from app.domain.moment_job import MomentSession, Rates, SearchWork, Transcript, TranscriptKey
from app.domain.moment_signals import SoundSecond


class MomentRepository(Protocol):
    """Stores the search of the current video (SQLite is the truth)."""

    def current(self) -> MomentSession | None:
        """The stored session, or `None`."""

    def save(self, session: MomentSession) -> None:
        """Replace the stored session."""


class TranscriptRepository(Protocol):
    """Keeps transcripts, so no video is transcribed twice."""

    def get(self, key: TranscriptKey) -> Transcript | None:
        """The saved transcript (it may be unfinished), or `None`."""

    def complete_for(self, video: str) -> list[Transcript]:
        """The finished transcripts of a video, newest first."""

    def save(self, transcript: Transcript) -> None:
        """Insert or replace a transcript."""


class ResultRepository(Protocol):
    """The finished results of searches, one per video, speech model and language choice."""

    def get(self, key: TranscriptKey, version: int) -> SearchWork | None:
        """The kept result made with prompts of this `version`, or `None`."""

    def save(self, key: TranscriptKey, version: int, work: SearchWork) -> None:
        """Keep a result, replacing an earlier one."""


class RateRepository(Protocol):
    """How fast searches were on this PC."""

    def rates(self, name: str) -> Rates | None:
        """What was measured under `name`, or `None`."""

    def save_rates(self, name: str, rates: Rates) -> None:
        """Remember a measurement."""


@dataclass(frozen=True, slots=True)
class Download:
    """Something that still has to be fetched before the first search."""

    name: str
    size: int


@dataclass(frozen=True, slots=True)
class ModelPaths:
    """The files "Find moments" runs on."""

    runtime: Path
    language_model: Path
    sound_model: Path


class MomentModels(Protocol):
    """The local language model, the program that runs it and the sound classifier."""

    def missing(self) -> list[Download]:
        """What is not on this PC yet."""

    def ensure(self, on_progress: ProgressCallback, cancel: CancelToken) -> ModelPaths:
        """Download what is missing (each file checked by size and checksum).

        Raises:
            StepFailedError: `no_internet`, `disk_full` or `model_download_failed`.
            Cancelled: when stopped.
        """


class AudioDownloader(Protocol):
    """Fetches only the sound of a whole video."""

    def download_audio(
        self, url: str, target_stem: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> Path:
        """Download the sound and return the file.

        Raises:
            StepFailedError: when the download fails.
            Cancelled: when stopped.
        """


class Recordings(Protocol):
    """Reads the 16 kHz sound file of a whole video."""

    def levels(self, recording: Path, cancel: CancelToken) -> list[float]:
        """Loudness (dB) of every tenth of a second."""

    def cut(self, recording: Path, start: float, end: float, target: Path) -> None:
        """Write the seconds `start` to `end` to their own sound file."""

    def listen(self, piece: Path, sound_model: Path, cancel: CancelToken) -> list[SoundSecond]:
        """Loudness and reactions (laughter, shouting, applause) of every second of a file."""


class ListeningSession(Protocol):
    """Speech to text with one loaded model, for long recordings."""

    def detect(self, sample: Path, cancel: CancelToken) -> Mapping[str, float]:
        """The likeliest languages of a short sound file with their probabilities.

        Raises:
            StepFailedError: `transcription_failed`.
        """

    def transcribe(
        self, piece: Path, language: str, on_progress: ProgressCallback, cancel: CancelToken
    ) -> list[CaptionWord]:
        """The words of a sound file in `language`, with times from its start.

        Raises:
            StepFailedError: `transcription_failed`.
            Cancelled: when stopped.
        """


class Listener(Protocol):
    """Opens speech to text for long recordings."""

    def listen(self, model: Path) -> AbstractContextManager[ListeningSession]:
        """A session; the model's memory is given back at the end."""


class ModelSession(Protocol):
    """A loaded local language model."""

    def ask(
        self,
        system: str,
        user: str,
        schema: Mapping[str, Any],
        cancel: CancelToken,
        *,
        again: bool = False,
    ) -> str:
        """The model's answer, forced into the shape of `schema`.

        `again` asks a second time with a little more freedom, after an unusable answer.

        Raises:
            StepFailedError: `model_failed`.
            Cancelled: when stopped.
        """


class LanguageModel(Protocol):
    """Runs the local language model."""

    def open(
        self, paths: ModelPaths, cancel: CancelToken, variation: int = 0
    ) -> AbstractContextManager[ModelSession]:
        """Load the model (on the graphics card when there is room, else on the processor).

        Variation 0 answers the same every time; "Search again" asks for another one.
        """


class ReplaySource(Protocol):
    """Reads a link's details; used for YouTube's "Most replayed" data."""

    def read(self, url: str) -> dict[str, Any]:
        """The metadata dictionary of a link.

        Raises:
            SourceError: when the link cannot be read.
        """


class TranscriptWords(Protocol):
    """The saved words of a video, for captions of its moments."""

    def words(self, video: str, language: str | None) -> Sequence[CaptionWord] | None:
        """Words (times from the start of the video) in `language` (`None` = any), or `None`."""
