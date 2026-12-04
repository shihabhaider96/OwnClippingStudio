"""Burns captions with the real FFmpeg and libass: the bundled font, shaped, in order, colored."""

import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from app.domain.caption_pictures import caption_pictures
from app.domain.caption_settings import CaptionSettings, CaptionTemplate
from app.domain.captions import CaptionLine, CaptionWord
from app.domain.clip_style import ClipStyle
from app.infrastructure.ass_subtitles import LibassMetrics, build_ass
from app.infrastructure.font_metrics import BundledFontMetrics, font_path
from tests.test_ffmpeg_style_real import SIZE, make_video, render

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")

WIDTH, HEIGHT = 1080, 1920
YELLOW_SETTINGS = CaptionSettings(template=CaptionTemplate.WORD_HIGHLIGHT)
CLASSIC = CaptionSettings(template=CaptionTemplate.CLASSIC)


def spoken(*words: str) -> CaptionLine:
    """A caption line with one word per second."""
    return CaptionLine(
        tuple(CaptionWord(word, i * 1000, (i + 1) * 1000) for i, word in enumerate(words))
    )


def draw(line: CaptionLine, settings: CaptionSettings, folder: Path) -> tuple[bytes, float]:
    """The first moment of a caption on black, as RGB pixels, and the width it was measured at."""
    folder.mkdir(parents=True, exist_ok=True)
    metrics = LibassMetrics(BundledFontMetrics())
    pictures = caption_pictures([line], settings, (WIDTH, HEIGHT), 10000, 0, metrics)
    document, fonts = build_ass(pictures, (WIDTH, HEIGHT), settings, metrics)
    (folder / "captions.ass").write_text(document, encoding="utf-8")
    (folder / "fonts").mkdir(exist_ok=True)
    for font in fonts:
        shutil.copyfile(font_path(font), folder / "fonts" / f"{font.value}.ttf")
    frame = subprocess.run(
        [
            *["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s={WIDTH}x{HEIGHT}"],
            *["-vf", "ass=captions.ass:fontsdir=fonts:shaping=complex", "-frames:v", "1"],
            *["-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
        ],
        cwd=folder,
        capture_output=True,
        check=True,
    ).stdout
    block = pictures[0].block
    widest = max(metrics.width(block.font, row, block.size) for row in block.lines)
    return frame, widest


def columns(frame: bytes, wanted: str) -> list[int]:
    """Columns holding white (or yellow) pixels."""
    found = set()
    for offset in range(0, len(frame), 3):
        red, green, blue = frame[offset : offset + 3]
        if red > 180 and green > 150 and (blue > 180 if wanted == "white" else blue < 120):
            found.add(offset // 3 % WIDTH)
    return sorted(found)


@pytest.mark.parametrize(
    "words",
    [
        ("hello", "captions"),
        ("یہ", "ویڈیو", "ضرور", "دیکھیں"),
        ("हिन्दी", "की", "किताब"),
    ],
)
def test_libass_draws_our_font_shaped_as_measured(words: tuple[str, ...], tmp_path: Path) -> None:
    """A fallback font or unshaped letters would not have the measured width."""
    frame, measured = draw(spoken(*words), CLASSIC, tmp_path)
    ink = columns(frame, "white")
    assert ink[-1] - ink[0] == pytest.approx(measured, rel=0.05, abs=8)
    assert (ink[0] + ink[-1]) / 2 == pytest.approx(WIDTH / 2, abs=12)


@pytest.mark.parametrize(
    ("words", "right_to_left"),
    [(("پہلا", "دوسرا"), True), (("اردو", "WWW", "زبان", "ہے"), True), (("पहला", "दूसरा"), False)],
)
def test_the_first_word_is_highlighted_on_the_side_reading_starts(
    words: tuple[str, ...], right_to_left: bool, tmp_path: Path
) -> None:
    frame, _ = draw(spoken(*words), YELLOW_SETTINGS, tmp_path)
    white, yellow = columns(frame, "white"), columns(frame, "yellow")
    assert white and yellow
    middle = (min(white[0], yellow[0]) + max(white[-1], yellow[-1])) / 2
    center = sum(yellow) / len(yellow)
    assert center > middle if right_to_left else center < middle


@pytest.fixture(scope="module")
def video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A plain grey video with sound."""
    return make_video(tmp_path_factory.mktemp("captions") / "grey.mp4", sound=True)


def test_a_clip_is_exported_with_its_captions(video: Path, tmp_path: Path) -> None:
    style = ClipStyle(captions=replace(CLASSIC, template=CaptionTemplate.BOXED))
    lines = (CaptionLine((CaptionWord("WWWWWW", 0, 3000),)),)

    def bright(path: Path) -> int:
        """Bright pixels of the frame at one second: the drawn text."""
        frame = subprocess.run(
            [
                *["ffmpeg", "-v", "error", "-ss", "1.0", "-i", str(path), "-frames:v", "1"],
                *["-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"],
            ],
            capture_output=True,
            check=True,
        ).stdout
        assert len(frame) == SIZE[0] * SIZE[1]
        return sum(value > 230 for value in frame)

    plain = bright(render(video, tmp_path / "plain.mp4.part", ClipStyle()))
    burned = bright(render(video, tmp_path / "burned.mp4.part", style, captions=lines))
    assert burned > plain + 500
