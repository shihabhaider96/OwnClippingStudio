"""Draws Urdu and Hindi with the real FFmpeg: letters, not boxes, shaped and in order."""

import shutil
import subprocess
from pathlib import Path

import pytest

from app.domain.clip_style import ClipStyle
from app.domain.style_layout import Font, PlacedLine
from app.domain.template_catalog import IntroTemplate
from app.domain.text_script import script_runs
from app.infrastructure import ffmpeg_render
from app.infrastructure.ffmpeg_style import _Texts
from app.infrastructure.font_metrics import BundledFontMetrics, font_path, shape
from tests.test_ffmpeg_style_real import SIZE as CLIP_SIZE
from tests.test_ffmpeg_style_real import make_video, render

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")

URDU = "یہ ویڈیو ضرور دیکھیں"
HINDI = "हिन्दी की किताब ज़रूर पढ़ें"
SAMPLES = [
    (Font.NASKH, URDU),
    (Font.NASKH, "کیا آپ تیار ہیں؟ ٹھیک ہے۔"),  # noqa: RUF001 - the Urdu full stop is meant
    (Font.NASKH, "Part 2 آ رہا ہے!"),
    (Font.DEVANAGARI, HINDI),
    (Font.DEVANAGARI, "क्षत्रिय श्रद्धा स्थिति ₹100"),
    (Font.DEVANAGARI, "Top 5 हिन्दी Tips!"),
]
WIDTH, HEIGHT = 1600, 220
SIZE = 80


def draw(line: PlacedLine, folder: Path) -> bytes:
    """Draw one line exactly as a styled clip would, white on black, as gray pixels."""
    texts = _Texts(BundledFontMetrics())
    filters = texts.draw(line, "white", line.top)
    for name, text in texts.files.items():
        (folder / name).write_text(text, encoding="utf-8", newline="")
    for font in texts.fonts:
        shutil.copyfile(font_path(font), folder / f"{font.value}.ttf")
    return subprocess.run(
        [
            *["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=black:s={WIDTH}x{HEIGHT}"],
            *["-vf", filters, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"],
        ],
        cwd=folder,
        capture_output=True,
        check=True,
    ).stdout


def inked_columns(frame: bytes) -> list[int]:
    """The columns that have something drawn in them."""
    return [x for x in range(WIDTH) if max(frame[x::WIDTH]) > 60]


@pytest.mark.parametrize(("font", "text"), SAMPLES)
def test_the_font_has_a_glyph_for_everything(font: Font, text: str) -> None:
    for _, run in script_runs(text):
        assert all(glyph.codepoint != 0 for glyph in shape(font, run).glyph_infos), run


@pytest.mark.parametrize(("font", "text"), SAMPLES)
def test_the_drawn_width_is_the_measured_width(font: Font, text: str, tmp_path: Path) -> None:
    columns = inked_columns(draw(PlacedLine(font, SIZE, text, 20), tmp_path))
    measured = BundledFontMetrics().width(font, text, SIZE)
    # Ink is a little narrower than the advance width (side bearings).
    assert columns[-1] - columns[0] == pytest.approx(measured, rel=0.04, abs=6)


def test_a_right_to_left_line_puts_its_last_word_on_the_left(tmp_path: Path) -> None:
    """In "<Urdu> WWWW" read from the right, the Latin word is the left end of the line."""
    latin = draw(PlacedLine(Font.NASKH, SIZE, "WWWW", 20), tmp_path)
    mixed = draw(PlacedLine(Font.NASKH, SIZE, "اردو WWWW", 20, right_to_left=True), tmp_path)
    first_latin, first_mixed = inked_columns(latin)[0], inked_columns(mixed)[0]
    width = inked_columns(latin)[-1] - first_latin - 4

    def crop(frame: bytes, left: int) -> list[bool]:
        """Which pixels of a column range are bright."""
        rows = range(HEIGHT)
        return [frame[y * WIDTH + x] > 128 for y in rows for x in range(left, left + width)]

    pairs = zip(crop(latin, first_latin), crop(mixed, first_mixed), strict=True)
    differing = sum(a != b for a, b in pairs)
    assert differing < 0.1 * sum(crop(latin, first_latin))


@pytest.fixture(scope="module")
def video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A plain grey video with sound."""
    return make_video(tmp_path_factory.mktemp("scripts") / "grey.mp4", sound=True)


def white_pixels(path: Path) -> list[bool]:
    """Where the white letters of the hook are, in a full size frame one second in."""
    frame = subprocess.run(
        [
            *["ffmpeg", "-v", "error", "-ss", "1.0", "-i", str(path), "-frames:v", "1"],
            *["-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"],
        ],
        capture_output=True,
        check=True,
    ).stdout
    assert len(frame) == CLIP_SIZE[0] * CLIP_SIZE[1]
    return [value > 200 for value in frame]


@pytest.mark.parametrize("text", [URDU, HINDI])
def test_an_urdu_or_hindi_hook_is_not_empty_boxes(
    video: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    style = ClipStyle(IntroTemplate.HOOK_TEXT, intro_text=text)
    real = white_pixels(render(video, tmp_path / "real.mp4.part", style))
    # The same graph drawn with the Latin hook font: every letter is missing there.
    monkeypatch.setattr(ffmpeg_render, "font_path", lambda _: font_path(Font.ANTON))
    boxes = white_pixels(render(video, tmp_path / "boxes.mp4.part", style))
    assert sum(real) > 200
    differing = sum(a != b for a, b in zip(real, boxes, strict=True))
    assert differing > 0.5 * sum(real)
