"""Shorts thumbnails: frame scoring, default words, text fitting and keeping off the face."""

from itertools import pairwise

import pytest

from app.domain.safe_area import SafeArea
from app.domain.style_layout import Font
from app.domain.thumbnail import (
    HEIGHT,
    WIDTH,
    Design,
    FrameStats,
    Region,
    ThumbnailError,
    ThumbnailTemplate,
    default_text,
    faces_to_avoid,
    head_pixels,
    highlighted_rows,
    inside,
    key_word,
    layout_text,
    pick_frames,
    score_frames,
    shorten,
    text_zone,
    validate_design,
    zoom_window,
)
from app.infrastructure.font_metrics import BundledFontMetrics

METRICS = BundledFontMetrics()
SAFE = SafeArea.of(WIDTH, HEIGHT, is_vertical=True)
FACE = Region(0.3, 0.25, 0.4, 0.2)


def frame(time: float, **changes: object) -> FrameStats:
    """A sharp, well lit frame with a face, changed as the test needs."""
    values: dict[str, object] = {"sharpness": 100.0, "brightness": 120.0, "face": FACE}
    values.update(changes)
    return FrameStats(time, **values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "worse",
    [
        {"sharpness": 10.0},
        {"brightness": 20.0},
        {"brightness": 245.0},
        {"face": None},
        {"face": Region(0.45, 0.3, 0.1, 0.05)},
        {"eyes_closed": 0.9},
    ],
)
def test_a_worse_frame_scores_lower(worse: dict[str, object]) -> None:
    good, bad = score_frames([frame(2), frame(3, **worse)])
    assert good > bad


def test_an_expressive_face_scores_higher() -> None:
    calm, lively = score_frames([frame(2), frame(3, expression=0.8)])
    assert lively > calm


def test_frames_skip_the_first_and_last_second_and_are_spread_out() -> None:
    stats = [frame(i / 2, expression=1.0 if i in (0, 59) else 0.1) for i in range(60)]
    picked = pick_frames(stats, 30.0)
    times = sorted(candidate.time for candidate in picked)
    assert len(picked) == 4
    assert times[0] >= 1.0 and times[-1] <= 29.0
    assert min(b - a for a, b in pairwise(times)) >= 1.5


def test_a_short_clip_still_offers_frames() -> None:
    assert pick_frames([frame(0.0), frame(0.5), frame(1.0)], 1.5)
    assert len(pick_frames([frame(i / 2) for i in range(8)], 4.0)) >= 3


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("I faked blindness in one eye for years", "I faked blindness"),
        ("Running for my life at a football match?", "Running for my life"),
        ("The Coventry story | My Podcast #shorts 🔥", "The Coventry story"),
        ("Stay hungry", "Stay hungry"),
        ("I Tried Cooking With @someone - Podcast #5", "I Tried Cooking"),
    ],
)
def test_long_titles_become_a_few_words(title: str, expected: str) -> None:
    assert shorten(title) == expected


def test_the_default_prefers_the_hook_line_then_the_style_text_then_the_title() -> None:
    assert default_text("Hook line", "Typed", "Title") == "Hook line"
    assert default_text("", "Typed text", "Title") == "Typed text"
    assert default_text("", "", "My Talk") == "My Talk"


def test_the_key_word_is_a_number_or_the_longest_meaningful_word() -> None:
    assert key_word(["I", "lost", "500", "pounds"]) == 2
    assert key_word(["the", "hardest", "day"]) == 1
    assert key_word(["استخارہ", "کیا", "ہے"]) == 0
    assert key_word([]) is None


def test_a_word_split_over_lines_stays_colored() -> None:
    rows = highlighted_rows(["SUPERCALI", "FRAGILE DAY"], ["SUPERCALIFRAGILE", "DAY"], 0)
    assert rows == [[("SUPERCALI", True)], [("FRAGILE", True), ("DAY", False)]]


@pytest.mark.parametrize("template", list(ThumbnailTemplate))
@pytest.mark.parametrize(
    "face",
    [None, FACE, Region(0.3, 0.12, 0.4, 0.2), Region(0.3, 0.55, 0.4, 0.2)],
)
@pytest.mark.parametrize("text", ["One day", "The most unbelievable thing ever", "یہ بہت ضروری ہے"])
def test_text_stays_in_the_safe_area_and_off_the_face(
    template: ThumbnailTemplate, face: Region | None, text: str
) -> None:
    layout = layout_text(text, template, face, METRICS)
    padding = 40 if layout.box else 0
    top, bottom = layout.top - padding, layout.top + layout.block.height + padding
    assert SAFE.top <= top and bottom <= SAFE.bottom
    widest = max(
        METRICS.width(layout.block.font, line, layout.block.size) for line in layout.block.lines
    )
    assert widest <= SAFE.width - 2 * padding
    if face is not None:
        head_top, head_bottom = head_pixels(face)
        assert bottom <= head_top or top >= head_bottom


def test_the_other_side_is_used_when_the_face_is_in_the_way() -> None:
    face_on_top = Region(0.3, 0.14, 0.4, 0.2)
    assert text_zone(ThumbnailTemplate.BIG_TOP, face_on_top)[2] is False
    face_low = Region(0.3, 0.55, 0.4, 0.2)
    assert text_zone(ThumbnailTemplate.BIG_BOTTOM, face_low)[2] is True


def test_short_text_is_bigger_than_long_text_and_urdu_has_its_own_font() -> None:
    short = layout_text("WOW", ThumbnailTemplate.BIG_BOTTOM, FACE, METRICS)
    long = layout_text(
        "extraordinarily complicated things " * 2, ThumbnailTemplate.BIG_BOTTOM, FACE, METRICS
    )
    assert short.block.size > long.block.size
    urdu = layout_text("استخارہ کا مطلب", ThumbnailTemplate.BOXED, FACE, METRICS)
    assert urdu.block.font is Font.NASKH and urdu.block.right_to_left and urdu.box
    hindi = layout_text("सबसे बड़ी बात", ThumbnailTemplate.BIG_TOP, FACE, METRICS)
    assert hindi.block.font is Font.DEVANAGARI


def test_face_zoom_enlarges_the_face_and_stays_inside_the_picture() -> None:
    face = Region(0.05, 0.3, 0.2, 0.1)
    window = zoom_window(face)
    assert window.x >= 0 and window.x + window.width <= 1
    assert inside(face, window).width > face.width
    assert zoom_window(None).width < 1


def test_choices_that_do_not_exist_are_refused() -> None:
    validate_design(Design(frame=2), 3)
    with pytest.raises(ThumbnailError):
        validate_design(Design(frame=3), 3)
    with pytest.raises(ThumbnailError):
        validate_design(Design(text="x" * 61), 3)


def test_text_avoids_all_real_faces_but_not_blurred_or_tiny_ones() -> None:
    left, right = Region(0.1, 0.3, 0.2, 0.1), Region(0.6, 0.35, 0.18, 0.1)
    blurred, tiny = Region(0.0, 0.0, 0.6, 0.3), Region(0.5, 0.8, 0.05, 0.03)
    around = faces_to_avoid([(left, 80.0), (right, 60.0), (blurred, 3.0), (tiny, 90.0)])
    assert around is not None
    assert (around.x, around.y) == (0.1, 0.3)
    assert around.x + around.width == pytest.approx(0.78)
    assert faces_to_avoid([(blurred, 3.0)]) is None
