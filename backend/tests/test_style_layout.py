"""Text never leaves the safe area: wrapping, shrinking and positions (fake and real fonts)."""

import pytest

from app.domain.part_numbering import PartNumbering
from app.domain.safe_area import SafeArea
from app.domain.style_animation import pop_max_scale
from app.domain.style_layout import (
    CARD_MAX_SIZE,
    Font,
    FontMetrics,
    PlacedLine,
    fit_block,
    follow_card_lines,
    hook_plan,
    teaser_card_lines,
    title_card_lines,
    wrap_text,
)
from app.infrastructure.font_metrics import BundledFontMetrics, font_path


class FakeMetrics:
    """Every letter is 0.6 of the size wide; a line is 1.2 sizes tall."""

    def width(self, font: Font, text: str, size: int) -> float:
        """Every character is 0.6 of the size wide."""
        return len(text) * size * 0.6

    def line_height(self, font: Font, size: int) -> float:
        """Lines are 1.2 of the size high."""
        return size * 1.2


FRAMES = [(1080, 1920), (540, 960), (1920, 1080), (960, 540), (640, 360), (720, 720)]
# 40 characters each: long words, one unbroken word, the widest letters, accents.
TEXTS = [
    "Wait for it",
    "This is a really long hook that goes on!",
    "W" * 40,
    "Supercalifragilisticexpialidocious yes!!",
    "Ünïcödé wörds äre fine tóö, åren't théy?",
    "a b c d e f g h i j k l m n o p q r s t",
    "یہ ویڈیو آخر تک ضرور دیکھیں، مزا آئے گا",
    "इस वीडियो को आखिर तक ज़रूर देखिए दोस्तों",
    "क्षत्रियक्षत्रियक्षत्रियक्षत्रियक्षत्रिय",
]


def inside(lines: tuple[PlacedLine, ...], width: int, height: int, metrics: FontMetrics) -> None:
    """Every line is within the safe area of the frame."""
    safe = SafeArea.of(width, height, is_vertical=height > width)
    assert lines
    for line in lines:
        assert metrics.width(line.font, line.text, line.size) <= safe.width, line
        assert line.top >= safe.top, line
        assert line.top + metrics.line_height(line.font, line.size) <= safe.bottom + 1, line


def words(lines: tuple[PlacedLine, ...]) -> str:
    """The text of the lines without spaces, to prove nothing was cut."""
    return "".join(line.text for line in lines).replace(" ", "")


def test_wrapping_breaks_at_spaces_and_only_splits_words_when_asked() -> None:
    metrics = FakeMetrics()
    assert wrap_text("one two three", Font.ANTON, 10, 50, metrics, break_words=False) == (
        "one two",
        "three",
    )
    assert wrap_text("abcdefghij", Font.ANTON, 10, 30, metrics, break_words=False) is None
    pieces = wrap_text("abcdefghij", Font.ANTON, 10, 30, metrics, break_words=True)
    assert pieces is not None and "".join(pieces) == "abcdefghij" and len(pieces) > 1


def test_a_long_word_shrinks_before_it_is_split() -> None:
    block = fit_block("abcdefghijkl", Font.ANTON, 400, 400, 100, 20, FakeMetrics())
    assert block.lines == ("abcdefghijkl",)
    assert 20 <= block.size < 100


def test_a_box_that_is_too_small_even_at_the_minimum_keeps_shrinking() -> None:
    block = fit_block("one two three four", Font.ANTON, 100, 20, 60, 30, FakeMetrics())
    assert block.size < 30
    assert block.height <= 20
    assert " ".join(block.lines) == "one two three four"


def test_short_text_uses_the_maximum_size() -> None:
    lines = title_card_lines("Hi", 1080, 1920, FakeMetrics())
    assert lines[0].size == int(1080 * CARD_MAX_SIZE)


@pytest.mark.parametrize(("width", "height"), FRAMES)
@pytest.mark.parametrize("text", TEXTS)
def test_every_template_text_stays_inside_the_safe_area(width: int, height: int, text: str) -> None:
    metrics = BundledFontMetrics()
    expected = text.replace(" ", "")
    for lines in (
        title_card_lines(text, width, height, metrics),
        follow_card_lines(text, width, height, metrics),
    ):
        inside(lines, width, height, metrics)
        assert words(lines) == expected
    teaser = teaser_card_lines(text, PartNumbering(1, 100), width, height, metrics)
    inside(teaser, width, height, metrics)
    assert words(teaser) == expected + "Part1of100"


@pytest.mark.parametrize(("width", "height"), FRAMES)
@pytest.mark.parametrize("text", TEXTS)
def test_the_hook_stays_inside_even_at_the_top_of_its_pop(
    width: int, height: int, text: str
) -> None:
    metrics = BundledFontMetrics()
    plan = hook_plan(text, width, height, metrics)
    safe = SafeArea.of(width, height, is_vertical=height > width)
    grow = pop_max_scale()
    assert words(plan.lines) == text.replace(" ", "")
    widest = max(metrics.width(line.font, line.text, line.size) for line in plan.lines)
    assert widest * grow <= safe.width
    padding = plan.lines[0].top
    half = (plan.layer_height - 2 * padding) * grow / 2
    assert plan.center_y - half >= safe.top - 1
    assert plan.center_y + half <= safe.bottom + 1


def test_blank_texts_use_the_defaults() -> None:
    metrics = FakeMetrics()
    assert words(hook_plan("   ", 1080, 1920, metrics).lines) == "Waitforit…"
    assert words(title_card_lines("", 1080, 1920, metrics)) == "Yourtitle"
    assert words(follow_card_lines("", 1080, 1920, metrics)) == "Followformore"


def test_line_breaks_in_a_text_become_spaces() -> None:
    lines = title_card_lines("one\ntwo\t three", 1080, 1920, FakeMetrics())
    assert " ".join(line.text for line in lines) == "one two three"


def test_the_teaser_shows_the_headline_above_the_part_line() -> None:
    lines = teaser_card_lines("", PartNumbering(1, 4), 1080, 1920, FakeMetrics())
    assert words(lines) == "Part2iscomingPart1of4"
    assert lines[-1].font is Font.BEBAS and lines[0].font is Font.POPPINS
    assert [line.top for line in lines] == sorted(line.top for line in lines)
    custom = teaser_card_lines("Stay tuned", PartNumbering(2, 4), 1080, 1920, FakeMetrics())
    assert words(custom) == "StaytunedPart2of4"


@pytest.mark.parametrize("text", ["", "Part 5 is coming"])
def test_the_last_clip_only_shows_its_part_line(text: str) -> None:
    lines = teaser_card_lines(text, PartNumbering(4, 4), 1080, 1920, FakeMetrics())
    assert [line.text for line in lines] == ["Part 4 of 4"]


def test_the_bundled_fonts_and_their_licenses_are_there() -> None:
    for font in Font:
        assert font_path(font).is_file()
    folder = font_path(Font.ANTON).parent
    for name in ("anton", "poppins", "bebasneue", "notonaskharabic", "notosansdevanagari"):
        assert "SIL OPEN FONT LICENSE" in (folder / f"{name}_OFL.txt").read_text(encoding="utf-8")
