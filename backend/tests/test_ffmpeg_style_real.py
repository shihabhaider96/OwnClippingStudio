"""Runs the real FFmpeg on a tiny video with every template (skips without it)."""

import shutil
import subprocess
from pathlib import Path

import pytest

from app.application.job_ports import CancelToken, RenderRequest
from app.domain.captions import CaptionLine
from app.domain.clip_settings import OutputMode
from app.domain.clip_style import ClipStyle
from app.domain.crop_path import CropKeyframe, CropPath
from app.domain.part_numbering import PartNumbering
from app.domain.template_catalog import IntroTemplate, OutroTemplate
from app.infrastructure.ffmpeg_render import FfmpegClipRenderer
from tests.test_ffmpeg_render_real import probe

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")

CLIP_SECONDS = 4.0
SIZE = (270, 480)


def make_video(path: Path, *, sound: bool) -> Path:
    """A 6 second plain grey 320x180 video, so drawn text is easy to find."""
    command = ["ffmpeg", "-v", "error", "-f", "lavfi"]
    command += ["-i", "color=c=gray:size=320x180:rate=25:duration=6"]
    if sound:
        command += ["-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-shortest"]
    subprocess.run([*command, "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


@pytest.fixture(scope="module")
def video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A plain grey video with sound."""
    return make_video(tmp_path_factory.mktemp("style") / "grey.mp4", sound=True)


@pytest.fixture(scope="module")
def silent_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A plain grey video without sound."""
    return make_video(tmp_path_factory.mktemp("style") / "silent.mp4", sound=False)


def render(
    source: Path,
    out: Path,
    style: ClipStyle,
    mode: OutputMode = OutputMode.CENTER_CROP,
    *,
    sound: bool = True,
    path: CropPath | None = None,
    captions: tuple[CaptionLine, ...] = (),
) -> Path:
    """Render seconds 1..5 of the test video with a style, at a small size."""
    request = RenderRequest(
        input_path=source,
        output_path=out,
        start_offset=1.0,
        length=CLIP_SECONDS,
        mode=mode,
        source_width=320,
        source_height=180,
        crop_path=path,
        position_offset=0.0,
        style=style,
        numbering=PartNumbering(1, 3),
        has_audio=sound,
        frame_rate=25.0,
        output_size=None if mode is OutputMode.ORIGINAL else SIZE,
        draft=True,
        captions=captions,
    )
    FfmpegClipRenderer(lambda: out.parent / "scratch").render(
        request, lambda _: None, CancelToken()
    )
    return out


def gray_frame(path: Path, second: float) -> bytes:
    """One frame as gray pixels."""
    return subprocess.run(
        [
            *["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(path), "-frames:v", "1"],
            *["-vf", "scale=54:96", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"],
        ],
        capture_output=True,
        check=True,
    ).stdout


def brightest(path: Path, second: float) -> int:
    """The brightest pixel of one moment."""
    return max(gray_frame(path, second))


def average(path: Path, second: float) -> float:
    """The mean brightness of one moment."""
    frame = gray_frame(path, second)
    return sum(frame) / len(frame)


@pytest.mark.parametrize(
    ("style", "seconds"),
    [
        (ClipStyle(IntroTemplate.HOOK_TEXT, intro_text="50% off: it's [here]; \\o/"), 4.0),
        (ClipStyle(IntroTemplate.TITLE_CARD), 5.5),
        (ClipStyle(IntroTemplate.ZOOM_PUNCH_IN), 4.0),
        (ClipStyle(IntroTemplate.FADE_IN), 4.0),
        (ClipStyle(outro=OutroTemplate.FOLLOW_FOR_MORE), 6.5),
        (ClipStyle(outro=OutroTemplate.PART_TEASER), 6.5),
        (ClipStyle(outro=OutroTemplate.FADE_OUT), 4.0),
        (ClipStyle(IntroTemplate.TITLE_CARD, OutroTemplate.PART_TEASER), 8.0),
        (ClipStyle(IntroTemplate.HOOK_TEXT, OutroTemplate.FOLLOW_FOR_MORE), 6.5),
    ],
)
def test_every_template_renders_with_the_expected_length(
    video: Path, tmp_path: Path, style: ClipStyle, seconds: float
) -> None:
    out = render(video, tmp_path / "out.mp4.part", style)
    info = probe(out)
    assert (info["width"], info["height"]) == SIZE
    assert info["duration"] == pytest.approx(seconds, abs=0.2)
    assert info["audio"] == 1.0
    assert list((tmp_path / "scratch").iterdir()) == []  # text files and fonts are removed


@pytest.mark.parametrize("mode", list(OutputMode))
def test_cards_work_with_every_output_format(video: Path, tmp_path: Path, mode: OutputMode) -> None:
    style = ClipStyle(IntroTemplate.TITLE_CARD, OutroTemplate.FADE_OUT)
    path = CropPath((CropKeyframe(0, 0.3), CropKeyframe(4000, 0.7)))
    follow = path if mode is OutputMode.FOLLOW_PERSON else None
    out = render(video, tmp_path / "out.mp4.part", style, mode, path=follow)
    size = (320, 180) if mode is OutputMode.ORIGINAL else SIZE
    assert (probe(out)["width"], probe(out)["height"]) == size


def test_a_video_without_sound_can_still_get_cards(silent_video: Path, tmp_path: Path) -> None:
    style = ClipStyle(outro=OutroTemplate.FOLLOW_FOR_MORE)
    out = render(silent_video, tmp_path / "out.mp4.part", style, sound=False)
    assert probe(out)["duration"] == pytest.approx(6.5, abs=0.2)
    assert probe(out)["audio"] == 1.0


def test_the_hook_text_appears_and_goes_away(video: Path, tmp_path: Path) -> None:
    out = render(video, tmp_path / "out.mp4.part", ClipStyle(IntroTemplate.HOOK_TEXT))
    assert brightest(out, 1.0) > 220  # white letters on the grey video
    assert brightest(out, 3.0) < 160  # gone after its 2 s window (half of a 4 s clip)


def test_the_fades_start_and_end_black(video: Path, tmp_path: Path) -> None:
    style = ClipStyle(IntroTemplate.FADE_IN, OutroTemplate.FADE_OUT)
    out = render(video, tmp_path / "out.mp4.part", style)
    assert average(out, 0.0) < 25
    assert average(out, 2.0) > 100
    assert average(out, 3.96) < 30


def test_the_cards_are_the_brand_gradient_with_white_words(video: Path, tmp_path: Path) -> None:
    style = ClipStyle(outro=OutroTemplate.PART_TEASER)
    out = render(video, tmp_path / "out.mp4.part", style)
    card = gray_frame(out, 5.0)
    assert max(card) > 220
    assert card[0] > card[-54]  # lighter at the top than at the bottom
