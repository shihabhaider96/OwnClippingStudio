"""Reads the 16 kHz mono sound file of a whole video: loudness, pieces and reactions.

Reactions (laughter, shouting, applause, crying) are heard by YAMNet, a small free sound
classifier (Apache 2.0) run by MediaPipe on the processor. The files are read in blocks, so a
three-hour recording never has to fit into memory at once.
"""

from __future__ import annotations

import logging
import wave
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from app.application.job_ports import CancelToken, StepFailedError
from app.domain.moment_signals import SoundSecond

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16_000
_TENTH = SAMPLE_RATE // 10
_FULL_SCALE = 32_768.0
# Quieter than anything audible; keeps the logarithm of digital silence finite.
_FLOOR = 1e-6
# Seconds read per block.
_BLOCK_SECONDS = 60
# The YAMNet classes that count as a reaction.
REACTIONS = (
    "Laughter",
    "Giggle",
    "Belly laugh",
    "Chuckle, chortle",
    "Shout",
    "Yell",
    "Screaming",
    "Cheering",
    "Applause",
    "Crying, sobbing",
)

Samples = npt.NDArray[np.float32]


def _blocks(recording: Path, cancel: CancelToken, block_samples: int) -> Iterator[Samples]:
    """The sound as numbers between -1 and 1, block by block.

    Raises:
        StepFailedError: `audio_failed` when the file is not the expected sound file.
        Cancelled: when stopped.
    """
    try:
        with wave.open(str(recording), "rb") as sound:
            shape = (sound.getframerate(), sound.getnchannels(), sound.getsampwidth())
            if shape != (SAMPLE_RATE, 1, 2):
                raise StepFailedError("audio_failed", f"Unexpected sound format {shape}")
            while frames := sound.readframes(block_samples):
                cancel.raise_if_cancelled()
                yield np.frombuffer(frames, dtype="<i2").astype(np.float32) / _FULL_SCALE
    except (OSError, wave.Error, EOFError) as error:
        raise StepFailedError("audio_failed", str(error)) from error


def decibels(samples: Samples, window: int) -> list[float]:
    """Loudness of every `window` samples (the last one may be shorter)."""
    levels: list[float] = []
    for start in range(0, len(samples), window):
        part = samples[start : start + window]
        rms = float(np.sqrt(np.mean(np.square(part))))
        levels.append(20.0 * float(np.log10(rms + _FLOOR)))
    return levels


class WavRecordings:
    """The real `Recordings`."""

    def levels(self, recording: Path, cancel: CancelToken) -> list[float]:
        """Loudness (dB) of every tenth of a second."""
        levels: list[float] = []
        for block in _blocks(recording, cancel, SAMPLE_RATE * _BLOCK_SECONDS):
            levels.extend(decibels(block, _TENTH))
        return levels

    def cut(self, recording: Path, start: float, end: float, target: Path) -> None:
        """Write the seconds `start` to `end` to their own sound file.

        Raises:
            StepFailedError: `audio_failed`.
        """
        try:
            with wave.open(str(recording), "rb") as source:
                source.setpos(min(round(start * SAMPLE_RATE), source.getnframes()))
                frames = source.readframes(max(0, round((end - start) * SAMPLE_RATE)))
                with wave.open(str(target), "wb") as piece:
                    piece.setparams(source.getparams())
                    piece.writeframes(frames)
        except (OSError, wave.Error, EOFError) as error:
            raise StepFailedError("audio_failed", str(error)) from error

    def listen(self, piece: Path, sound_model: Path, cancel: CancelToken) -> list[SoundSecond]:
        """Loudness and the strongest reaction of every whole second.

        Raises:
            StepFailedError: `audio_failed` or `model_failed`.
            Cancelled: when stopped.
        """
        loudness: list[float] = []
        reactions: dict[int, float] = {}
        with _classifier(sound_model) as classifier:
            offset = 0
            for block in _blocks(piece, cancel, SAMPLE_RATE * _BLOCK_SECONDS):
                loudness.extend(decibels(block, SAMPLE_RATE))
                for second, score in _reactions(classifier, block):
                    at = offset + second
                    reactions[at] = max(score, reactions.get(at, 0.0))
                offset += len(block) // SAMPLE_RATE
        return [SoundSecond(level, reactions.get(i, 0.0)) for i, level in enumerate(loudness)]


def _classifier(model: Path) -> Any:
    """MediaPipe's sound classifier with YAMNet, reporting only reactions.

    Raises:
        StepFailedError: `model_failed` when the model cannot be loaded.
    """
    # Imported here because MediaPipe is slow to import and only searches need it.
    from mediapipe.tasks.python import BaseOptions, audio

    try:
        options = audio.AudioClassifierOptions(
            # Handed over as bytes: MediaPipe cannot open paths with non-Latin letters.
            base_options=BaseOptions(model_asset_buffer=model.read_bytes()),
            max_results=-1,
            category_allowlist=list(REACTIONS),
        )
        return audio.AudioClassifier.create_from_options(options)
    except (OSError, RuntimeError, ValueError) as error:
        logger.warning("The sound classifier could not be loaded", exc_info=True)
        raise StepFailedError("model_failed", str(error)) from error


def _reactions(classifier: Any, samples: Samples) -> Iterator[tuple[int, float]]:
    """`(second, score)` for every second each classified window touches."""
    from mediapipe.tasks.python.components import containers

    data = containers.AudioData.create_from_array(samples, SAMPLE_RATE)
    results = classifier.classify(data)
    for number, result in enumerate(results):
        start_ms = result.timestamp_ms or 0
        following = results[number + 1].timestamp_ms if number + 1 < len(results) else None
        end_ms = following or start_ms + 975
        categories = result.classifications[0].categories if result.classifications else []
        score = max((float(category.score or 0.0) for category in categories), default=0.0)
        for second in range(start_ms // 1000, (end_ms - 1) // 1000 + 1):
            yield second, score
