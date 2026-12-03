"""Runs the real ffmpeg once to prove the framing filters are valid (skipped without ffmpeg)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from app.application.preview_ports import StreamLocation
from app.domain.clip_settings import OutputMode
from app.domain.framing import PREVIEW_HEIGHT, PREVIEW_WIDTH, framing_filter
from app.infrastructure.ffmpeg_frame import FfmpegFrameGrabber

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")


@pytest.fixture(scope="module")
def video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A 3 second 640x360 test video."""
    path = tmp_path_factory.mktemp("video") / "test.mp4"
    subprocess.run(
        [
            *["ffmpeg", "-v", "error", "-f", "lavfi"],
            *["-i", "testsrc=size=640x360:rate=10:duration=3"],
            *["-pix_fmt", "yuv420p", str(path)],
        ],
        check=True,
    )
    return path


@pytest.mark.parametrize("mode", list(OutputMode))
def test_every_mode_produces_a_jpeg(video: Path, mode: OutputMode) -> None:
    video_filter = framing_filter(mode, 30, PREVIEW_WIDTH, PREVIEW_HEIGHT)
    image = FfmpegFrameGrabber().grab(StreamLocation(str(video)), 1.0, video_filter)
    assert image[:2] == b"\xff\xd8"
