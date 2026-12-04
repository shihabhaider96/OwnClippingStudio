"""The speech-to-text tools around Whisper: model download, commands and output lines."""

import errno
import hashlib
import io
import socket
import sys
import urllib.error
import wave
from pathlib import Path
from typing import BinaryIO

import numpy as np
import pytest

from app.application.job_ports import Cancelled, CancelToken, StepFailedError
from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.captions import CaptionWord
from app.infrastructure.ffmpeg_audio import build_audio_command
from app.infrastructure.whisper_model import MODELS, ModelFile, ModelSpec, WhisperModelStore
from app.infrastructure.whisper_transcriber import ProcessSpeech, build_worker_command, parse_word
from app.infrastructure.whisper_worker import read_samples
from app.infrastructure.ytdlp_download import build_download_command

FILES = (
    ModelFile("config.json", 3),
    ModelFile("model.bin", 5, hashlib.sha256(b"model").hexdigest()),
)
BODIES = {"config.json": b"{ }", "model.bin": b"model"}
FAST = CaptionQuality.FAST
SMALL_MODELS = {
    quality: ModelSpec(quality.value, "https://x/", FILES) for quality in CaptionQuality
}


def store(
    tmp_path: Path, bodies: dict[str, bytes], asked: list[str], free: int = 10**9
) -> WhisperModelStore:
    """A store of tiny models served from memory; `free` is the space on the "drive"."""

    def opener(url: str) -> BinaryIO:
        """Stand in for the download connection."""
        name = url.rsplit("/", 1)[1]
        asked.append(name)
        return io.BytesIO(bodies[name])

    return WhisperModelStore(lambda: tmp_path, SMALL_MODELS, opener, lambda _: free)


def test_the_model_is_downloaded_once_with_progress(tmp_path: Path) -> None:
    asked: list[str] = []
    model = store(tmp_path, BODIES, asked)
    progress: list[float | None] = []
    assert not model.is_ready(FAST)
    folder = model.ensure(FAST, progress.append, CancelToken())
    assert model.is_ready(FAST) and (folder / "model.bin").read_bytes() == b"model"
    assert progress[-1] == 1.0
    model.ensure(FAST, progress.append, CancelToken())
    assert asked == ["config.json", "model.bin"]
    assert not model.is_ready(CaptionQuality.BETTER)  # each quality has its own model


@pytest.mark.parametrize("body", [b"mod", b"MODEL"])
def test_a_short_or_damaged_download_is_thrown_away(tmp_path: Path, body: bytes) -> None:
    model = store(tmp_path, {**BODIES, "model.bin": body}, [])
    with pytest.raises(StepFailedError) as failure:
        model.ensure(FAST, lambda _: None, CancelToken())
    assert failure.value.code == "model_download_failed"
    assert not model.is_ready(FAST)
    assert sorted(path.name for path in model.folder(FAST).iterdir()) == ["config.json"]


def test_a_download_that_cannot_fit_is_not_started(tmp_path: Path) -> None:
    asked: list[str] = []
    with pytest.raises(StepFailedError) as failure:
        store(tmp_path, BODIES, asked, free=2).ensure(FAST, lambda _: None, CancelToken())
    assert failure.value.code == "disk_full" and asked == []


def test_a_drive_that_fills_up_during_the_download_is_named(tmp_path: Path) -> None:
    def opener(url: str) -> BinaryIO:
        """Stand in for the download connection."""
        raise OSError(errno.ENOSPC, "No space left on device")

    model = WhisperModelStore(lambda: tmp_path, SMALL_MODELS, opener, lambda _: 10**9)
    with pytest.raises(StepFailedError) as failure:
        model.ensure(FAST, lambda _: None, CancelToken())
    assert failure.value.code == "disk_full"


def test_cancelling_the_download_leaves_no_half_file(tmp_path: Path) -> None:
    model = store(tmp_path, BODIES, [])
    token = CancelToken()
    token.cancel()
    with pytest.raises(Cancelled):
        model.ensure(FAST, lambda _: None, token)
    assert list(model.folder(FAST).iterdir()) == []


@pytest.mark.parametrize(
    ("reason", "code"),
    [(socket.gaierror("no such host"), "no_internet"), ("refused", "model_download_failed")],
)
def test_network_problems_get_a_clear_code(tmp_path: Path, reason: object, code: str) -> None:
    def opener(url: str) -> BinaryIO:
        """Stand in for the download connection."""
        raise urllib.error.URLError(reason)  # type: ignore[arg-type]

    model = WhisperModelStore(lambda: tmp_path, SMALL_MODELS, opener, lambda _: 10**9)
    with pytest.raises(StepFailedError) as failure:
        model.ensure(FAST, lambda _: None, CancelToken())
    assert failure.value.code == code


def test_the_pinned_model_files_are_complete() -> None:
    assert set(MODELS) == set(CaptionQuality)
    for spec in MODELS.values():
        assert {file.name for file in spec.files} == {
            "config.json",
            "model.bin",
            "tokenizer.json",
            "vocabulary.txt",
        }
        weights = next(file for file in spec.files if file.name == "model.bin")
        assert len(weights.sha256 or "") == 64 and weights.size > 100_000_000
        assert spec.base_url.startswith("https://huggingface.co/Systran/")


def test_the_speech_process_gets_the_language_only_when_chosen(tmp_path: Path) -> None:
    auto = build_worker_command(tmp_path, CaptionLanguage.AUTO)
    assert "--language" not in auto and "app.infrastructure.whisper_worker" in auto
    urdu = build_worker_command(tmp_path, CaptionLanguage.URDU)
    assert urdu[urdu.index("--language") + 1] == "ur"
    assert int(urdu[urdu.index("--threads") + 1]) >= 1


def test_word_lines_are_read_in_milliseconds() -> None:
    line = '[word] {"text": " سلام", "start": 1.25, "end": 1.9}'
    assert parse_word(line) == CaptionWord(" سلام", 1250, 1900)
    assert parse_word("[progress] 0.5") is None


# Stands in for the speech process: answers every request and says how many it has seen.
STAND_IN = """
import json, sys
for number, line in enumerate(sys.stdin, start=1):
    name = json.loads(line)["audio"].replace(chr(92), "/").rsplit("/", 1)[1]
    if name == "broken.wav":
        sys.exit("cannot read it")
    print('[word] {"text": "%s-%d", "start": 0.5, "end": 1.0}' % (name, number))
    print("[progress] 1.000")
    print("[done]", flush=True)
"""


def test_one_process_hears_every_sound_of_a_job(tmp_path: Path) -> None:
    speech = ProcessSpeech([sys.executable, "-c", STAND_IN])
    progress: list[float | None] = []
    try:
        first = speech.transcribe(tmp_path / "a.wav", progress.append, CancelToken())
        second = speech.transcribe(tmp_path / "b.wav", progress.append, CancelToken())
        assert [word.text for word in first + second] == ["a.wav-1", "b.wav-2"]
        assert progress == [1.0, 1.0]
        with pytest.raises(StepFailedError) as failure:
            speech.transcribe(tmp_path / "broken.wav", progress.append, CancelToken())
        assert failure.value.code == "transcription_failed"
        assert "cannot read it" in failure.value.detail
    finally:
        speech.close()


def test_cancelling_ends_the_speech_process(tmp_path: Path) -> None:
    token = CancelToken()
    hanging = (
        "import sys, time\n"
        "sys.stdin.readline()\n"
        "print('[progress] 0.1', flush=True)\n"
        "time.sleep(60)"
    )
    speech = ProcessSpeech([sys.executable, "-c", hanging])
    try:
        with pytest.raises(Cancelled):
            speech.transcribe(tmp_path / "a.wav", lambda _: token.cancel(), token)
    finally:
        speech.close()


def test_the_sound_is_cut_as_mono_16khz(tmp_path: Path) -> None:
    command = build_audio_command(tmp_path / "in.mp4", 3.0, 30.0, tmp_path / "out.wav")
    assert command[command.index("-ss") + 1] == "3.000"
    assert command.index("-t") < command.index("-i")
    assert command[command.index("-ar") + 1] == "16000"
    assert "-vn" in command and command[command.index("-ac") + 1] == "1"


def test_only_the_sound_of_the_section_is_downloaded(tmp_path: Path) -> None:
    command = build_download_command("https://a.com/v", tmp_path / "x", (0, 33), audio_only=True)
    assert command[command.index("-f") + 1] == "ba/w/b"
    assert "--merge-output-format" not in command
    assert command[command.index("--download-sections") + 1] == "*0-33"


def write_wav(path: Path, rate: int, samples: list[int]) -> None:
    """Write a short silent sound file."""
    with wave.open(str(path), "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes(np.array(samples, dtype="<i2").tobytes())


def test_the_cut_sound_is_read_as_numbers_between_minus_one_and_one(tmp_path: Path) -> None:
    write_wav(tmp_path / "cut.wav", 16_000, [0, 16_384, -32_768])
    assert read_samples(tmp_path / "cut.wav").tolist() == [0.0, 0.5, -1.0]


def test_sound_of_another_shape_is_refused(tmp_path: Path) -> None:
    write_wav(tmp_path / "other.wav", 44_100, [0])
    with pytest.raises(ValueError, match="16 kHz"):
        read_samples(tmp_path / "other.wav")
