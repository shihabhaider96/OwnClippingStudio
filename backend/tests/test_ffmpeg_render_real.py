"""Runs the real FFmpeg on a tiny video to prove the generated commands work (skips without it)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.application.cold_open_request import with_cold_open
from app.application.job_ports import CancelToken, ColdOpen, RenderRequest
from app.domain.clip_settings import OutputMode
from app.domain.clip_style import ClipStyle
from app.domain.crop_path import CropKeyframe, CropPath
from app.domain.template_catalog import IntroTemplate
from app.infrastructure.ffmpeg_commands import FILTER_FILE_THRESHOLD, build_video_filter
from app.infrastructure.ffmpeg_render import FfmpegClipRenderer

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")


@pytest.fixture(scope="module")
def video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A 6 second 640x360 test video with sound."""
    path = tmp_path_factory.mktemp("render") / "test.mp4"
    subprocess.run(
        [
            *[
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=640x360:rate=25:duration=6",
            ],
            *["-f", "lavfi", "-i", "sine=frequency=440:duration=6"],
            *["-pix_fmt", "yuv420p", "-shortest", str(path)],
        ],
        check=True,
    )
    return path


def probe(path: Path) -> dict[str, float]:
    """Width, height, duration and whether there is audio."""
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_streams",
            "-show_format",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    video_stream = next(s for s in data["streams"] if s["codec_type"] == "video")
    return {
        "width": video_stream["width"],
        "height": video_stream["height"],
        "duration": float(data["format"]["duration"]),
        "audio": float(any(s["codec_type"] == "audio" for s in data["streams"])),
    }


def render(video: Path, out: Path, mode: OutputMode, path: CropPath | None = None) -> list[float]:
    """Render seconds 1..4 of the test video; returns the progress values reported."""
    progress: list[float] = []
    request = RenderRequest(
        input_path=video,
        output_path=out,
        start_offset=1.0,
        length=3.0,
        mode=mode,
        source_width=640,
        source_height=360,
        crop_path=path,
        position_offset=-0.5,
    )
    FfmpegClipRenderer(lambda: out.parent).render(
        request, lambda value: progress.append(value or 0.0), CancelToken()
    )
    return progress


@pytest.mark.parametrize(
    ("mode", "size"),
    [
        (OutputMode.ORIGINAL, (640, 360)),
        (OutputMode.FIT_BLUR, (1080, 1920)),
        (OutputMode.CENTER_CROP, (1080, 1920)),
        (OutputMode.FOLLOW_PERSON, (1080, 1920)),
    ],
)
def test_every_mode_makes_an_exact_clip_of_the_right_size(
    video: Path, tmp_path: Path, mode: OutputMode, size: tuple[int, int]
) -> None:
    path = CropPath((CropKeyframe(0, 0.3), CropKeyframe(1500, 0.6), CropKeyframe(3000, 0.7)))
    out = tmp_path / f"{mode.value}.mp4.part"
    progress = render(video, out, mode, path if mode is OutputMode.FOLLOW_PERSON else None)
    info = probe(out)
    assert (info["width"], info["height"]) == size
    assert info["duration"] == pytest.approx(3.0, abs=0.15)
    assert info["audio"] == 1.0
    assert progress and progress[-1] == pytest.approx(1.0, abs=0.1)


def test_a_very_long_camera_path_is_passed_to_ffmpeg_as_a_file(video: Path, tmp_path: Path) -> None:
    frames = tuple(CropKeyframe(i * 10, 0.4 + (0.2 if i % 2 else 0.0)) for i in range(300))
    path = CropPath(frames)
    request = RenderRequest(
        video, tmp_path / "o.mp4.part", 1.0, 3.0, OutputMode.FOLLOW_PERSON, 640, 360, path, 0.0
    )
    assert len(build_video_filter(request)) > FILTER_FILE_THRESHOLD
    render(video, tmp_path / "long.mp4.part", OutputMode.FOLLOW_PERSON, path)
    assert probe(tmp_path / "long.mp4.part")["height"] == 1920
    assert list(tmp_path.glob("*.filter")) == []  # the filter file is removed again


def test_the_window_really_follows_the_path(video: Path, tmp_path: Path) -> None:
    """Frames at the left end and the right end of the path must differ."""
    path = CropPath((CropKeyframe(0, 0.2), CropKeyframe(3000, 0.8)))
    out = tmp_path / "follow.mp4.part"
    render(video, out, OutputMode.FOLLOW_PERSON, path)

    def frame_at(second: float) -> bytes:
        """The raw pixels of one moment."""
        return subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                str(second),
                "-i",
                str(out),
                "-frames:v",
                "1",
                "-vf",
                "scale=32:56",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "gray",
                "pipe:1",
            ],
            capture_output=True,
            check=True,
        ).stdout

    assert frame_at(0.1) != frame_at(2.9)


def test_a_failing_ffmpeg_reports_its_message(video: Path, tmp_path: Path) -> None:
    from app.application.job_ports import StepFailedError

    request = RenderRequest(
        tmp_path / "missing.mp4",
        tmp_path / "x.mp4.part",
        0.0,
        1.0,
        OutputMode.ORIGINAL,
        640,
        360,
        None,
        0.0,
    )
    with pytest.raises(StepFailedError) as caught:
        FfmpegClipRenderer(lambda: tmp_path).render(request, lambda _: None, CancelToken())
    assert caught.value.code == "ffmpeg_failed"
    assert "missing.mp4" in caught.value.detail


@pytest.mark.parametrize("silent", [False, True])
@pytest.mark.parametrize("intro", [IntroTemplate.NONE, IntroTemplate.TITLE_CARD])
def test_a_cold_open_is_played_before_the_clip(
    video: Path, tmp_path: Path, silent: bool, intro: IntroTemplate
) -> None:
    source = video
    if silent:
        source = tmp_path / "silent.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(video), "-an", "-c:v", "copy", str(source)],
            check=True,
        )
    out = tmp_path / "cold.mp4"
    request = RenderRequest(
        input_path=source,
        output_path=out,
        start_offset=0.0,
        length=3.0,
        mode=OutputMode.CENTER_CROP,
        source_width=640,
        source_height=360,
        crop_path=None,
        position_offset=0.0,
        style=ClipStyle(intro=intro),
        has_audio=not silent,
        frame_rate=25.0,
        output_size=(360, 640),
        draft=True,
    )
    FfmpegClipRenderer(lambda: tmp_path).render(
        with_cold_open(request, ColdOpen(source, 4.0, 2.0), 0), lambda _: None, CancelToken()
    )
    made = probe(out)
    # Cards bring their own silent sound track, so only a plain silent clip has none.
    assert made["audio"] == float(not silent or intro is not IntroTemplate.NONE)
    # The clip, the 2 seconds before it and, with a card, the card.
    card = made["duration"] - 5.0
    assert card == pytest.approx(0.0, abs=0.15) if intro is IntroTemplate.NONE else card > 1.0
