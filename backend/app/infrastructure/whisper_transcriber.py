"""Runs the speech-to-text process and reads its words."""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.application.job_ports import CancelToken, ProgressCallback, StepFailedError
from app.domain.caption_settings import CaptionLanguage
from app.domain.captions import CaptionWord
from app.infrastructure.process import LineProcess, ProcessEndedError, media_threads
from app.infrastructure.whisper_worker import DONE_LINE, PROGRESS_PREFIX, WORD_PREFIX

logger = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_MS = 1000


def build_worker_command(model: Path, language: CaptionLanguage) -> list[str]:
    """The command line of the speech-to-text process."""
    command = [
        sys.executable,
        # UTF-8 mode: Urdu and Hindi words must survive the pipe on Windows.
        *["-X", "utf8", "-m", "app.infrastructure.whisper_worker"],
        *["--model", str(model), "--threads", str(media_threads())],
    ]
    if language.code is not None:
        command += ["--language", language.code]
    return command


def parse_word(line: str) -> CaptionWord | None:
    """The word of a `[word]` line, or `None` for any other line."""
    if not line.startswith(WORD_PREFIX):
        return None
    data = json.loads(line[len(WORD_PREFIX) :])
    return CaptionWord(data["text"], round(data["start"] * _MS), round(data["end"] * _MS))


class ProcessSpeech:
    """One speech-to-text process for a whole caption job: the model is loaded only once."""

    def __init__(self, command: list[str]) -> None:
        """Remember how to start the process; it starts with the first sound."""
        self._command = command
        self._process: LineProcess | None = None

    def transcribe(
        self, audio: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> list[CaptionWord]:
        """The words spoken in `audio`, with times from its start.

        Raises:
            StepFailedError: `transcription_failed` with the process's last lines.
            Cancelled: when stopped.
        """
        cancel.raise_if_cancelled()
        words: list[CaptionWord] = []

        def on_line(line: str) -> None:
            """Collect words and pass progress on."""
            word = parse_word(line)
            if word is not None:
                words.append(word)
            elif line.startswith(PROGRESS_PREFIX):
                on_progress(float(line[len(PROGRESS_PREFIX) :]))

        if self._process is None:
            self._process = LineProcess(self._command, cwd=_BACKEND_DIR)
        request = json.dumps({"audio": str(audio.resolve())}, ensure_ascii=False)
        try:
            self._process.request(request, DONE_LINE, on_line, cancel)
        except ProcessEndedError as error:
            logger.warning("Speech to text failed (%s): %s", error.code, error.tail)
            raise StepFailedError("transcription_failed", error.tail) from error
        return words

    def close(self) -> None:
        """End the process, which gives the memory of the model back."""
        if self._process is not None:
            self._process.close()
            self._process = None


class ProcessTranscriber:
    """Speech to text with faster-whisper, below normal priority, on all cores but one."""

    @contextmanager
    def open(self, model: Path, language: CaptionLanguage) -> Iterator[ProcessSpeech]:
        """A session for one caption job."""
        speech = ProcessSpeech(build_worker_command(model.resolve(), language))
        try:
            yield speech
        finally:
            speech.close()
