"""Speech to text in its own process: `python -m app.infrastructure.whisper_worker`.

A separate process runs below normal priority like FFmpeg, can be cancelled at any moment, and
gives the memory of the model (also on the graphics card) back when it ends. It loads the model
once, then reads one request per line from its input (`{"audio": "<path>"}`) and prints progress,
words and a "done" line that `whisper_transcriber.py` reads. It ends when its input is closed.
"""

from __future__ import annotations

import argparse
import json
import sys
import wave
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt

from app.infrastructure.cuda_libraries import add_to_search_path

if TYPE_CHECKING:
    from faster_whisper import WhisperModel

PROGRESS_PREFIX = "[progress] "
WORD_PREFIX = "[word] "
DONE_LINE = "[done]"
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


def transcribe(model: WhisperModel, audio: Path, language: str | None) -> None:
    """Transcribe one sound file with word times and print the result."""
    segments, info = model.transcribe(
        read_samples(audio),
        language=language,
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
    print(DONE_LINE, flush=True)


def main(arguments: list[str] | None = None) -> int:
    """Load the model, then answer requests until the input is closed."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--language", default=None)
    parser.add_argument("--threads", type=int, required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--compute-type", default="int8")
    options = parser.parse_args(arguments)
    if options.device == "cuda":
        add_to_search_path()
    # Imported here because it is slow and only this process needs it.
    from faster_whisper import WhisperModel

    model = WhisperModel(
        options.model,
        device=options.device,
        compute_type=options.compute_type,
        cpu_threads=options.threads,
        local_files_only=True,
    )
    for line in sys.stdin:
        if line.strip():
            transcribe(model, Path(json.loads(line)["audio"]), options.language)
    return 0


if __name__ == "__main__":
    sys.exit(main())
