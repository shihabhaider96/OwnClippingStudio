"""Cuts the sound of a clip out of a media file with FFmpeg, in the form speech to text wants."""

from __future__ import annotations

import logging
from pathlib import Path

from app.application.job_ports import CancelToken, StepFailedError
from app.infrastructure.ffmpeg_commands import render_threads
from app.infrastructure.process import run_streaming

logger = logging.getLogger(__name__)

# Whisper works on mono sound at 16 kHz.
_SAMPLE_RATE = "16000"


def build_audio_command(media: Path, start: float, length: float, target: Path) -> list[str]:
    """The FFmpeg command writing `length` seconds from `start` as a mono 16 kHz wave file."""
    return [
        *["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"],
        *["-threads", str(render_threads())],
        *["-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(media)],
        *["-vn", "-ac", "1", "-ar", _SAMPLE_RATE, "-c:a", "pcm_s16le", str(target)],
    ]


class FfmpegAudioExtractor:
    """Runs FFmpeg below normal priority."""

    def extract(
        self, media: Path, start: float, length: float, target: Path, cancel: CancelToken
    ) -> None:
        """Write the sound of the clip to `target`.

        Raises:
            StepFailedError: `audio_failed` (with FFmpeg's message) or `ffmpeg_missing`.
            Cancelled: when stopped.
        """
        command = build_audio_command(media.resolve(), start, length, target.resolve())
        try:
            code, tail = run_streaming(command, lambda _: None, cancel)
        except FileNotFoundError as error:
            raise StepFailedError("ffmpeg_missing", "ffmpeg was not found on PATH.") from error
        if code != 0 or not target.is_file():
            logger.warning("ffmpeg could not cut the sound (%s): %s", code, tail)
            raise StepFailedError("audio_failed", tail)
