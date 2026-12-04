"""Tests for using the graphics card and falling back to the processor. No real tool is run."""

import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from app.application.graphics import GraphicsService
from app.application.job_ports import Cancelled, CancelToken, RenderRequest, StepFailedError
from app.domain.caption_settings import CaptionLanguage
from app.domain.clip_settings import OutputMode
from app.domain.graphics import GpuInfo, GpuPart, GpuReason
from app.infrastructure import database, ffmpeg_render
from app.infrastructure.cuda_libraries import REQUIRED, find_library, library_folders
from app.infrastructure.ffmpeg_commands import NVENC_ARGUMENTS, build_render_command
from app.infrastructure.ffmpeg_render import FfmpegClipRenderer
from app.infrastructure.gpu_probe import NvidiaProbe, build_encoder_test, parse_gpu
from app.infrastructure.storage_settings import SqliteStorageSettings
from app.infrastructure.whisper_transcriber import (
    ProcessSpeech,
    ProcessTranscriber,
    build_worker_command,
)
from tests.job_fakes import FakeGraphicsProbe

CARD = GpuInfo("Quadro P1000", "582.67", 4096 * 1024**2, 3400 * 1024**2)

# Stand-ins for the speech process: one that always dies, one that answers with a word.
DYING = "import sys; sys.stdin.readline(); sys.exit('CUDA out of memory')"
ANSWERING = (
    "import sys\n"
    "for _ in sys.stdin:\n"
    '    print(\'[word] {"text": "hi", "start": 0, "end": 1}\', flush=True)\n'
    "    print('[done]', flush=True)\n"
)


@pytest.fixture
def settings(tmp_path: Path) -> SqliteStorageSettings:
    """Storage settings over a fresh database."""
    connection = database.connect(tmp_path / "jobs.db")
    try:
        database.migrate(connection)
    finally:
        connection.close()
    return SqliteStorageSettings(tmp_path / "jobs.db")


def service(
    settings: SqliteStorageSettings, probe: FakeGraphicsProbe | None = None
) -> GraphicsService:
    """A graphics service whose card can do both things unless told otherwise."""
    return GraphicsService(
        probe or FakeGraphicsProbe(CARD, GpuPart(), GpuPart(compute_type="int8_float32")),
        settings,
    )


def test_the_card_is_used_by_default_and_can_be_switched_off(
    settings: SqliteStorageSettings,
) -> None:
    graphics = service(settings)
    assert graphics.export_on_gpu()
    assert graphics.speech_compute_type() == "int8_float32"
    graphics.set_enabled(False)
    assert not graphics.export_on_gpu() and graphics.speech_compute_type() is None
    assert not service(settings).status().enabled


def test_without_a_card_nothing_is_tried(settings: SqliteStorageSettings) -> None:
    probe = FakeGraphicsProbe()
    graphics = service(settings, probe)
    graphics.wait()
    status = graphics.status()
    assert status.gpu is None and probe.checks == 0
    assert status.export.reason is status.captions.reason is GpuReason.NO_GPU
    assert not graphics.export_on_gpu() and graphics.speech_compute_type() is None


def test_each_part_is_used_on_its_own(settings: SqliteStorageSettings) -> None:
    probe = FakeGraphicsProbe(CARD, GpuPart(GpuReason.DRIVER_TOO_OLD), GpuPart(compute_type="int8"))
    graphics = service(settings, probe)
    assert not graphics.export_on_gpu()
    assert graphics.speech_compute_type() == "int8"


def test_a_check_that_crashes_leaves_the_processor_path(settings: SqliteStorageSettings) -> None:
    class Broken(FakeGraphicsProbe):
        """A probe whose export check blows up."""

        def check_export(self) -> GpuPart:
            """Fail unexpectedly."""
            raise RuntimeError("driver crashed")

    graphics = service(settings, Broken(CARD))
    graphics.wait()
    assert graphics.status().export.reason is GpuReason.FAILED
    assert not graphics.export_on_gpu()


def completed(code: int, out: str = "", err: str = "") -> subprocess.CompletedProcess[str]:
    """The answer of a pretend program."""
    return subprocess.CompletedProcess([], code, out, err)


def test_nvidia_smi_output_is_read() -> None:
    gpu = parse_gpu("Quadro P1000, 582.67, 4096, 3488\n")
    assert gpu == GpuInfo("Quadro P1000", "582.67", 4096 * 1024**2, 3488 * 1024**2)
    assert parse_gpu("") is None
    assert parse_gpu("No devices were found") is None
    assert NvidiaProbe(lambda _: completed(9, "x")).read_gpu() is None


def test_a_pc_without_nvidia_smi_has_no_card() -> None:
    def missing(_: list[str]) -> subprocess.CompletedProcess[str]:
        """Behave like a program that is not installed."""
        raise FileNotFoundError("nvidia-smi")

    probe = NvidiaProbe(missing)
    assert probe.read_gpu() is None
    assert probe.check_export().reason is GpuReason.FAILED


def test_the_encoder_is_tried_with_the_settings_of_the_clips() -> None:
    command = build_encoder_test()
    start = command.index("-c:v")
    assert tuple(command[start : start + len(NVENC_ARGUMENTS)]) == NVENC_ARGUMENTS
    assert NvidiaProbe(lambda _: completed(0)).check_export().available
    old = completed(1, err="The minimum required Nvidia driver for nvenc is 610.00 or newer")
    assert NvidiaProbe(lambda _: old).check_export().reason is GpuReason.DRIVER_TOO_OLD


@pytest.mark.parametrize(
    ("answer", "part"),
    [
        ('{"missing": [], "compute_types": ["int8", "int8_float32"]}', "int8_float32"),
        ('{"missing": ["cublas64_12.dll"], "compute_types": []}', GpuReason.LIBRARIES_MISSING),
        ('{"missing": [], "compute_types": []}', GpuReason.NO_GPU),
        ("rubbish", GpuReason.FAILED),
    ],
)
def test_the_cuda_check_answer_is_understood(answer: str, part: str) -> None:
    result = NvidiaProbe(lambda _: completed(0, answer + "\n")).check_captions()
    assert (result.compute_type or result.reason) == part


def test_a_cuda_library_that_cannot_load_counts_as_missing() -> None:
    result = NvidiaProbe(lambda _: completed(1, err="OSError")).check_captions()
    assert result.reason is GpuReason.LIBRARIES_MISSING


def test_the_cuda_libraries_come_from_the_venv(tmp_path: Path) -> None:
    folder = tmp_path / "nvidia" / "cublas" / "bin"
    folder.mkdir(parents=True)
    (folder / REQUIRED[0]).write_bytes(b"")
    folders = library_folders(tmp_path)
    assert folders == [folder]
    assert find_library(REQUIRED[0], folders) == folder / REQUIRED[0]
    assert find_library("nothing.dll", folders) is None


def request(tmp_path: Path, draft: bool = False) -> RenderRequest:
    """A plain centre-crop clip."""
    return RenderRequest(
        input_path=tmp_path / "in.mp4",
        output_path=tmp_path / "out.mp4.part",
        start_offset=0.0,
        length=10.0,
        mode=OutputMode.CENTER_CROP,
        source_width=1920,
        source_height=1080,
        crop_path=None,
        position_offset=0.0,
        draft=draft,
    )


def test_only_the_video_encoder_differs_on_the_card(tmp_path: Path) -> None:
    clip = request(tmp_path)
    processor = build_render_command(clip, "null", filter_is_file=False)
    card = build_render_command(clip, "null", filter_is_file=False, on_gpu=True)
    assert "libx264" in processor and "h264_nvenc" not in processor
    assert "h264_nvenc" in card and "libx264" not in card and "-crf" not in card
    # Sound, container and filters are the same.
    assert processor[processor.index("-c:a") :] == card[card.index("-c:a") :]
    assert processor[: processor.index("-c:v")] == card[: card.index("-c:v")]


Run = Callable[..., tuple[int, str]]


def fake_ffmpeg(codes: dict[str, int], tried: list[str], tail: str = "nvenc failed") -> Run:
    """Stand in for FFmpeg: exit with the code chosen per encoder and write the output on 0."""

    def run(command: list[str], *_: object, **__: object) -> tuple[int, str]:
        """Pretend to encode."""
        encoder = command[command.index("-c:v") + 1]
        tried.append(encoder)
        code = codes[encoder]
        output = Path(command[-1])
        output.write_bytes(b"partial" if code else b"clip")
        return code, tail if code else ""

    return run


def render(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run: Run, draft: bool = False) -> Path:
    """Render one clip with the card switched on."""
    monkeypatch.setattr(ffmpeg_render, "run_streaming", run)
    clip = request(tmp_path, draft)
    renderer = FfmpegClipRenderer(lambda: tmp_path / "temp", use_gpu=lambda: True)
    renderer.render(clip, lambda _: None, CancelToken())
    return clip.output_path


def test_a_clip_is_encoded_on_the_card(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tried: list[str] = []
    out = render(tmp_path, monkeypatch, fake_ffmpeg({"h264_nvenc": 0}, tried))
    assert tried == ["h264_nvenc"] and out.read_bytes() == b"clip"


def test_a_clip_the_card_fails_on_is_made_on_the_processor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tried: list[str] = []
    out = render(tmp_path, monkeypatch, fake_ffmpeg({"h264_nvenc": 1, "libx264": 0}, tried))
    assert tried == ["h264_nvenc", "libx264"] and out.read_bytes() == b"clip"


def test_when_both_fail_the_clip_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tried: list[str] = []
    with pytest.raises(StepFailedError) as caught:
        render(tmp_path, monkeypatch, fake_ffmpeg({"h264_nvenc": 1, "libx264": 1}, tried))
    assert caught.value.code == "ffmpeg_failed" and len(tried) == 2


def test_a_full_disk_or_a_cancel_is_not_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tried: list[str] = []
    full = fake_ffmpeg({"h264_nvenc": 1}, tried, "No space left on device")
    with pytest.raises(StepFailedError) as caught:
        render(tmp_path, monkeypatch, full)
    assert caught.value.code == "disk_full" and tried == ["h264_nvenc"]

    def cancelled(*_: object, **__: object) -> tuple[int, str]:
        """Behave like a run the person cancelled."""
        raise Cancelled

    with pytest.raises(Cancelled):
        render(tmp_path, monkeypatch, cancelled)


def test_previews_stay_on_the_processor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tried: list[str] = []
    render(tmp_path, monkeypatch, fake_ffmpeg({"libx264": 0}, tried), draft=True)
    assert tried == ["libx264"]


def test_the_speech_process_is_told_to_use_the_card(tmp_path: Path) -> None:
    processor = build_worker_command(tmp_path, CaptionLanguage.AUTO)
    card = build_worker_command(tmp_path, CaptionLanguage.AUTO, "int8_float32")
    assert "--device" not in processor
    assert card == [*processor, "--device", "cuda", "--compute-type", "int8_float32"]
    with ProcessTranscriber(lambda: "int8").open(tmp_path, CaptionLanguage.AUTO) as speech:
        assert isinstance(speech, ProcessSpeech)


def test_speech_that_fails_on_the_card_continues_on_the_processor(tmp_path: Path) -> None:
    speech = ProcessSpeech([sys.executable, "-c", DYING], [sys.executable, "-c", ANSWERING])
    try:
        for _ in range(2):
            words = speech.transcribe(tmp_path / "a.wav", lambda _: None, CancelToken())
            assert [word.text for word in words] == ["hi"]
    finally:
        speech.close()


def test_speech_that_fails_on_both_is_a_failure(tmp_path: Path) -> None:
    command = [sys.executable, "-c", DYING]
    speech = ProcessSpeech(command, list(command))
    try:
        with pytest.raises(StepFailedError) as caught:
            speech.transcribe(tmp_path / "a.wav", lambda _: None, CancelToken())
    finally:
        speech.close()
    assert caught.value.code == "transcription_failed"


def test_a_draft_request_keeps_its_fast_settings(tmp_path: Path) -> None:
    draft = replace(request(tmp_path), draft=True)
    assert "ultrafast" in build_render_command(draft, "null", filter_is_file=False)
