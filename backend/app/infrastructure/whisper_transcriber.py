"""Runs the speech-to-text process and reads its words."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from app.application.job_ports import CancelToken, ProgressCallback, StepFailedError
from app.domain.caption_settings import CaptionLanguage
from app.domain.captions import CaptionWord
from app.infrastructure.ffmpeg_commands import render_threads
from app.infrastructure.process import run_streaming
from app.infrastructure.whisper_worker import PROGRESS_PREFIX, WORD_PREFIX

logger = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_MS = 1000


def build_transcribe_command(audio: Path, model: Path, language: CaptionLanguage) -> list[str]:
    """The command line of the speech-to-text process."""
    command = [
        sys.executable,
        # UTF-8 mode: Urdu and Hindi words must survive the pipe on Windows.
        *["-X", "utf8", "-m", "app.infrastructure.whisper_worker"],
        *["--audio", str(audio), "--model", str(model), "--threads", str(render_threads())],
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


class ProcessTranscriber:
    """Speech to text with faster-whisper, below normal priority, on all cores but one."""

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
            StepFailedError: `transcription_failed` with the process's last lines.
            Cancelled: when stopped.
        """
        words: list[CaptionWord] = []

        def on_line(line: str) -> None:
            word = parse_word(line)
            if word is not None:
                words.append(word)
            elif line.startswith(PROGRESS_PREFIX):
                on_progress(float(line[len(PROGRESS_PREFIX) :]))

        command = build_transcribe_command(audio.resolve(), model.resolve(), language)
        code, tail = run_streaming(command, on_line, cancel, cwd=_BACKEND_DIR)
        if code != 0:
            logger.warning("Speech to text failed (%s): %s", code, tail)
            raise StepFailedError("transcription_failed", tail)
        return words
