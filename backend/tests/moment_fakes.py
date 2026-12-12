"""Fake ports of "Find moments": no model, speech to text or sound classifier is run."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.application.heavy_work import HeavySlot
from app.application.job_ports import Cancelled, CancelToken, ProgressCallback, StepFailedError
from app.application.moment_listening import Listening
from app.application.moment_ports import Download, ModelPaths
from app.application.moment_service import MomentService, SearchTools
from app.domain.captions import CaptionWord
from app.domain.moment_signals import SoundSecond
from app.domain.source import SourceError
from app.infrastructure.moment_repository import (
    SqliteMomentRepository,
    SqliteRateRepository,
    SqliteResultRepository,
    SqliteTranscriptRepository,
)
from tests.job_fakes import Engine, FakeAudio, FakeModel

_SENTENCE_NUMBER = re.compile(r"^\[(\d+)\]", re.MULTILINE)


class FakeMomentModels:
    """Models that are "downloaded" at their first use."""

    def __init__(self) -> None:
        """Nothing is downloaded yet."""
        self.ready = False
        self.error: StepFailedError | None = None

    def missing(self) -> list[Download]:
        """Stand-in sizes until the models count as downloaded."""
        return [] if self.ready else [Download("language", 1000), Download("sound", 10)]

    def ensure(self, on_progress: ProgressCallback, cancel: CancelToken) -> ModelPaths:
        """Pretend to download, or fail as the test asked."""
        if self.error:
            raise self.error
        on_progress(1.0)
        self.ready = True
        return ModelPaths(Path("server.exe"), Path("model.gguf"), Path("sound.tflite"))


class FakeRecordings:
    """A recording that is quiet everywhere."""

    def __init__(self) -> None:
        """Remember the pieces that were cut."""
        self.cuts: list[tuple[float, float]] = []
        self.seconds = 0

    def levels(self, recording: Path, cancel: CancelToken) -> list[float]:
        """The same loudness for ten hours."""
        return [-30.0] * 360_000

    def cut(self, recording: Path, start: float, end: float, target: Path) -> None:
        """Remember the piece and write a stand-in file."""
        self.cuts.append((start, end))
        self.seconds = round(end - start)
        target.write_bytes(b"piece")

    def listen(self, piece: Path, sound_model: Path, cancel: CancelToken) -> list[SoundSecond]:
        """Every second of the last piece sounds the same."""
        return [SoundSecond(-30.0)] * self.seconds


def talk(sentences: int, words: int = 8, word_ms: int = 500) -> list[CaptionWord]:
    """Speech as sentences of `words` words, each ending with a full stop and a short pause."""
    spoken: list[CaptionWord] = []
    at = 0
    for sentence in range(sentences):
        for word in range(words):
            text = f"s{sentence}w{word}" + ("." if word == words - 1 else "")
            spoken.append(CaptionWord(text, at, at + word_ms - 50))
            at += word_ms
        at += 1000
    return spoken


class FakeListener:
    """Speech to text that "hears" prepared words in every piece."""

    def __init__(self) -> None:
        """Forty sentences of English in each piece."""
        self.words = talk(40)
        self.languages: dict[str, float] = {"en": 0.9}
        self.transcribed: list[str] = []
        self.detections = 0
        self.closed = 0
        # The transcription with this number (from 0) waits until the search is stopped.
        self.block_on: int | None = None
        self.blocked = threading.Event()

    @contextmanager
    def listen(self, model: Path) -> Iterator[FakeListener]:
        """One session."""
        try:
            yield self
        finally:
            self.closed += 1

    def detect(self, sample: Path, cancel: CancelToken) -> Mapping[str, float]:
        """The configured probabilities."""
        self.detections += 1
        return self.languages

    def transcribe(
        self, piece: Path, language: str, on_progress: ProgressCallback, cancel: CancelToken
    ) -> list[CaptionWord]:
        """The prepared words, or wait to be stopped."""
        if self.block_on == len(self.transcribed):
            self.blocked.set()
            stopped = threading.Event()
            cancel.on_cancel(stopped.set)
            stopped.wait(10)
            raise Cancelled
        self.transcribed.append(language)
        on_progress(0.5)
        return list(self.words)


def picks(start: int, end: int, score: int = 90, **extra: Any) -> dict[str, Any]:
    """One entry of a model answer."""
    return {
        "start": start,
        "end": end,
        "category": "story",
        "score": score,
        "title": f"Title {start}",
        "hook": f"Hook {start}",
        "punch": end,
        **extra,
    }


def default_answer(system: str, user: str) -> str:
    """Propose the first five sentences of a window; confirm whatever is checked."""
    numbers = [int(n) for n in _SENTENCE_NUMBER.findall(user)]
    if "CLIP START" not in user:
        return json.dumps({"moments": [picks(numbers[0], numbers[0] + 4)]})
    inside = user.split("CLIP START")[1].split("CLIP END")[0]
    chosen = [int(n) for n in _SENTENCE_NUMBER.findall(inside)]
    review = {**picks(chosen[0], chosen[-1]), "summary": "Summary", "change": 0}
    return json.dumps({**review, "self_contained": True})


class FakeLanguageModel:
    """A model whose answers a test decides."""

    def __init__(self) -> None:
        """Answers sensibly unless a test replaces `answer`."""
        self.answer: Callable[[str, str], str] = default_answer
        self.asked: list[tuple[str, str, bool]] = []
        self.opened = 0
        self.closed = 0
        self.variations: list[int] = []
        self.error: StepFailedError | None = None

    @contextmanager
    def open(
        self, paths: ModelPaths, cancel: CancelToken, variation: int = 0
    ) -> Iterator[FakeLanguageModel]:
        """One loaded model."""
        if self.error:
            raise self.error
        self.opened += 1
        self.variations.append(variation)
        try:
            yield self
        finally:
            self.closed += 1

    def ask(
        self,
        system: str,
        user: str,
        schema: Mapping[str, Any],
        cancel: CancelToken,
        *,
        again: bool = False,
    ) -> str:
        """Remember the question and answer it."""
        cancel.raise_if_cancelled()
        self.asked.append((system, user, again))
        return self.answer(system, user)


class FakeReplays:
    """No "Most replayed" data unless a test sets it."""

    def __init__(self) -> None:
        """An empty metadata dictionary."""
        self.metadata: dict[str, Any] = {}
        self.error: SourceError | None = None

    def read(self, url: str) -> dict[str, Any]:
        """The configured metadata."""
        if self.error:
            raise self.error
        return self.metadata


@dataclass
class Search:
    """A moment service around fakes and a real SQLite file."""

    service: MomentService
    speech: FakeModel
    models: FakeMomentModels
    recordings: FakeRecordings
    listener: FakeListener
    model: FakeLanguageModel
    replays: FakeReplays
    audio: FakeAudio


def make_search(engine: Engine, slot: HeavySlot) -> Search:
    """A search wired to the engine's fakes; its database lies in the engine's work folder."""
    database = engine.folders.work / "jobs.db"
    speech, models, recordings = FakeModel(), FakeMomentModels(), FakeRecordings()
    listener, model, replays, audio = (
        FakeListener(),
        FakeLanguageModel(),
        FakeReplays(),
        FakeAudio(),
    )
    transcripts = SqliteTranscriptRepository(database)
    listening = Listening(
        transcripts, engine.downloader, engine.probe, audio, recordings, listener, engine.folders
    )
    service = MomentService(
        SearchTools(
            repository=SqliteMomentRepository(database),
            transcripts=transcripts,
            speech_models=speech,
            models=models,
            listening=listening,
            language_model=model,
            replays=replays,
            rates=SqliteRateRepository(database),
            results=SqliteResultRepository(database),
            on_card=lambda: False,
        ),
        slot,
    )
    return Search(service, speech, models, recordings, listener, model, replays, audio)
