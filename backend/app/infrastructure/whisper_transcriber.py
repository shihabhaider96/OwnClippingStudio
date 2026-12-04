"""Runs the speech-to-text process and reads its words."""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from app.application.job_ports import CancelToken, ProgressCallback, StepFailedError
from app.domain.caption_settings import CaptionLanguage
from app.domain.captions import CaptionWord
from app.infrastructure.process import LineProcess, ProcessEndedError, media_threads
from app.infrastructure.whisper_worker import (
    DONE_LINE,
    LANGUAGE_PREFIX,
    PROGRESS_PREFIX,
    WORD_PREFIX,
)

logger = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_MS = 1000


def build_worker_command(
    model: Path, language: CaptionLanguage, gpu_compute: str | None = None
) -> list[str]:
    """The command line of the speech-to-text process.

    With `gpu_compute` (a CTranslate2 number format) it runs on the graphics card.
    """
    command = [
        sys.executable,
        # UTF-8 mode: Urdu and Hindi words must survive the pipe on Windows.
        *["-X", "utf8", "-m", "app.infrastructure.whisper_worker"],
        *["--model", str(model), "--threads", str(media_threads())],
    ]
    if language.code is not None:
        command += ["--language", language.code]
    if gpu_compute is not None:
        command += ["--device", "cuda", "--compute-type", gpu_compute]
    return command


def parse_word(line: str) -> CaptionWord | None:
    """The word of a `[word]` line, or `None` for any other line."""
    if not line.startswith(WORD_PREFIX):
        return None
    data = json.loads(line[len(WORD_PREFIX) :])
    return CaptionWord(data["text"], round(data["start"] * _MS), round(data["end"] * _MS))


class ProcessSpeech:
    """One speech-to-text process for a whole caption job: the model is loaded only once."""

    def __init__(self, command: list[str], fallback: list[str] | None = None) -> None:
        """Remember how to start the process; it starts with the first sound.

        `fallback` is used from then on when `command` (the graphics card) fails.
        """
        self._command = command
        self._fallback = fallback
        self._process: LineProcess | None = None

    def transcribe(
        self,
        audio: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
        language: str | None = None,
    ) -> list[CaptionWord]:
        """The words spoken in `audio`, with times from its start.

        `language` overrides the session's language for this sound.

        Raises:
            StepFailedError: `transcription_failed` with the process's last lines.
            Cancelled: when stopped.
        """
        cancel.raise_if_cancelled()
        return self._with_fallback(lambda: self._words(audio, on_progress, cancel, language))

    def detect(self, audio: Path, cancel: CancelToken) -> dict[str, float]:
        """The likeliest languages of a short sound file, with their probabilities.

        Raises:
            StepFailedError: `transcription_failed`.
            Cancelled: when stopped.
        """
        cancel.raise_if_cancelled()
        return self._with_fallback(lambda: self._languages(audio, cancel))

    def _with_fallback[Answer](self, attempt: Callable[[], Answer]) -> Answer:
        """Run `attempt`; when the graphics card fails, once more on the processor."""
        try:
            return attempt()
        except StepFailedError:
            if self._fallback is None:
                raise
            logger.warning("Speech to text failed on the graphics card; using the processor")
            self.close()
            self._command, self._fallback = self._fallback, None
            return attempt()

    def _languages(self, audio: Path, cancel: CancelToken) -> dict[str, float]:
        """`detect` with the current command."""
        found: dict[str, float] = {}

        def on_line(line: str) -> None:
            """Collect the reported probabilities."""
            if line.startswith(LANGUAGE_PREFIX):
                found.update(json.loads(line[len(LANGUAGE_PREFIX) :]))

        self._request({"detect": str(audio.resolve())}, on_line, cancel)
        return found

    def _words(
        self,
        audio: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
        language: str | None,
    ) -> list[CaptionWord]:
        """`transcribe` with the current command."""
        words: list[CaptionWord] = []

        def on_line(line: str) -> None:
            """Collect words and pass progress on."""
            word = parse_word(line)
            if word is not None:
                words.append(word)
            elif line.startswith(PROGRESS_PREFIX):
                on_progress(float(line[len(PROGRESS_PREFIX) :]))

        request = {"audio": str(audio.resolve())}
        if language is not None:
            request["language"] = language
        self._request(request, on_line, cancel)
        return words

    def _request(
        self, request: dict[str, str], on_line: Callable[[str], None], cancel: CancelToken
    ) -> None:
        """Send one request to the process, starting it first when needed.

        Raises:
            StepFailedError: `transcription_failed` with the process's last lines.
            Cancelled: when stopped.
        """
        if self._process is None:
            self._process = LineProcess(self._command, cwd=_BACKEND_DIR)
        try:
            self._process.request(
                json.dumps(request, ensure_ascii=False), DONE_LINE, on_line, cancel
            )
        except ProcessEndedError as error:
            logger.warning("Speech to text failed (%s): %s", error.code, error.tail)
            raise StepFailedError("transcription_failed", error.tail) from error

    def close(self) -> None:
        """End the process, which gives the memory of the model back."""
        if self._process is not None:
            self._process.close()
            self._process = None


class LongListening:
    """A speech session as "Find moments" uses it: the language is chosen per piece."""

    def __init__(self, speech: ProcessSpeech) -> None:
        """Wrap a speech process."""
        self._speech = speech

    def detect(self, sample: Path, cancel: CancelToken) -> dict[str, float]:
        """The likeliest languages of a short sound file."""
        return self._speech.detect(sample, cancel)

    def transcribe(
        self, piece: Path, language: str, on_progress: ProgressCallback, cancel: CancelToken
    ) -> list[CaptionWord]:
        """The words of a sound file in `language`."""
        return self._speech.transcribe(piece, on_progress, cancel, language)


class ProcessTranscriber:
    """Speech to text with faster-whisper, below normal priority.

    It runs on the graphics card when asked, otherwise on all cores but one.
    """

    def __init__(self, gpu_compute: Callable[[], str | None] = lambda: None) -> None:
        """`gpu_compute` says, per caption job, whether and how to use the card."""
        self._gpu_compute = gpu_compute

    @contextmanager
    def listen(self, model: Path) -> Iterator[LongListening]:
        """A session for the long recordings of "Find moments"."""
        with self.open(model, CaptionLanguage.AUTO) as speech:
            yield LongListening(speech)

    @contextmanager
    def open(self, model: Path, language: CaptionLanguage) -> Iterator[ProcessSpeech]:
        """A session for one caption job."""
        processor = build_worker_command(model.resolve(), language)
        compute = self._gpu_compute()
        speech = (
            ProcessSpeech(processor)
            if compute is None
            else ProcessSpeech(build_worker_command(model.resolve(), language, compute), processor)
        )
        try:
            yield speech
        finally:
            speech.close()
