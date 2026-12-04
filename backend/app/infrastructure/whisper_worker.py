"""Speech to text in its own process: `python -m app.infrastructure.whisper_worker`.

A separate process runs below normal priority like FFmpeg, can be cancelled at any moment, and
gives the memory of the model back when it ends. It prints progress and words as lines that
`whisper_transcriber.py` reads.
"""

from __future__ import annotations

import argparse
import json
import sys
import wave
from pathlib import Path

import numpy as np
import numpy.typing as npt

PROGRESS_PREFIX = "[progress] "
WORD_PREFIX = "[word] "
_BEAM_SIZE = 5
_SAMPLE_RATE = 16_000
_FULL_SCALE = 32_768.0


def read_samples(path: Path) -> npt.NDArray[np.float32]:
    """The sound FFmpeg cut (16 kHz, mono, 16-bit WAV) as numbers between -1 and 1.

    Read here instead of by faster-whisper's own decoder: that one calls PyAV, and current PyAV
    releases no longer accept its arguments.
    """
    with wave.open(str(path), "rb") as sound:
        shape = (sound.getframerate(), sound.getnchannels(), sound.getsampwidth())
        if shape != (_SAMPLE_RATE, 1, 2):
            raise ValueError(f"expected 16 kHz mono 16-bit sound, got {shape}")
        frames = sound.readframes(sound.getnframes())
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / _FULL_SCALE


def main(arguments: list[str] | None = None) -> int:
    """Transcribe one sound file with word times and print the result."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--language", default=None)
    parser.add_argument("--threads", type=int, required=True)
    options = parser.parse_args(arguments)
    # Imported here because it is slow and only this process needs it.
    from faster_whisper import WhisperModel

    model = WhisperModel(
        options.model,
        device="cpu",
        compute_type="int8",
        cpu_threads=options.threads,
        local_files_only=True,
    )
    segments, info = model.transcribe(
        read_samples(Path(options.audio)),
        language=options.language,
        beam_size=_BEAM_SIZE,
        word_timestamps=True,
        # Skips silence, where Whisper otherwise tends to invent words.
        vad_filter=True,
        condition_on_previous_text=False,
    )
    for segment in segments:
        for word in segment.words or []:
            data = {"text": word.word, "start": word.start, "end": word.end}
            print(WORD_PREFIX + json.dumps(data, ensure_ascii=False), flush=True)
        if info.duration > 0:
            print(f"{PROGRESS_PREFIX}{min(1.0, segment.end / info.duration):.3f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
