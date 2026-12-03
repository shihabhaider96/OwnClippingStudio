"""Style rules, ported with the same cases from the Android app's tests.

From: `StyleTimelineTest`, `SafeAreaTest`, `TextFitTest`, `PartNumberingTest`,
`StyleAnimationTest`.
"""

import pytest

from app.domain.clip_settings import ClipRange, OutputMode
from app.domain.clip_style import ClipStyle, PreviewPart, StyleError, StyleErrorCode, validate_style
from app.domain.part_numbering import PartNumbering
from app.domain.safe_area import SafeArea
from app.domain.style_animation import (
    fade_in_level,
    fade_out_level,
    pop_max_scale,
    pop_scale,
    text_alpha,
    zoom_scale,
)
from app.domain.style_preview import preview_range, preview_size
from app.domain.style_timeline import StyleTimeline
from app.domain.template_catalog import IntroTemplate, OutroTemplate, intro_spec, outro_spec
from app.domain.text_fit import fit_text_size

# -- StyleTimelineTest -------------------------------------------------------------------


def test_no_style_adds_nothing() -> None:
    timeline = StyleTimeline.of(ClipStyle(), 30_000)
    assert (timeline.total_ms, timeline.intro_window_ms, timeline.outro_window_ms) == (30_000, 0, 0)
    assert ClipStyle().is_none


def test_cards_add_their_duration() -> None:
    style = ClipStyle(IntroTemplate.TITLE_CARD, OutroTemplate.FOLLOW_FOR_MORE)
    timeline = StyleTimeline.of(style, 30_000)
    assert (timeline.intro_card_ms, timeline.outro_card_ms) == (1_500, 2_500)
    assert (timeline.total_ms, timeline.intro_window_ms) == (34_000, 0)
    assert not style.is_none


def test_effects_stay_inside_the_clip() -> None:
    style = ClipStyle(IntroTemplate.HOOK_TEXT, OutroTemplate.FADE_OUT)
    timeline = StyleTimeline.of(style, 30_000)
    assert (timeline.intro_window_ms, timeline.outro_window_ms) == (2_500, 700)
    assert timeline.total_ms == 30_000


def test_a_short_clip_limits_each_window_to_half() -> None:
    style = ClipStyle(IntroTemplate.ZOOM_PUNCH_IN, OutroTemplate.FADE_OUT)
    timeline = StyleTimeline.of(style, 1_000)
    assert (timeline.intro_window_ms, timeline.outro_window_ms) == (500, 500)


def test_the_catalog_knows_which_templates_take_text() -> None:
    assert intro_spec(IntroTemplate.HOOK_TEXT).has_text
    assert intro_spec(IntroTemplate.TITLE_CARD).has_text
    assert not intro_spec(IntroTemplate.ZOOM_PUNCH_IN).has_text
    assert outro_spec(OutroTemplate.PART_TEASER).has_text
    assert not outro_spec(OutroTemplate.FADE_OUT).has_text
    assert intro_spec(IntroTemplate.HOOK_TEXT).max_text_length == 40


def test_texts_longer_than_40_characters_are_refused() -> None:
    validate_style(ClipStyle(IntroTemplate.HOOK_TEXT, intro_text="x" * 40))
    with pytest.raises(StyleError) as caught:
        validate_style(ClipStyle(outro=OutroTemplate.FOLLOW_FOR_MORE, outro_text="x" * 41))
    assert caught.value.code is StyleErrorCode.TEXT_TOO_LONG


def test_a_preview_keeps_only_its_half_of_the_style() -> None:
    style = ClipStyle(IntroTemplate.HOOK_TEXT, OutroTemplate.PART_TEASER, "a", "b")
    assert style.only(PreviewPart.INTRO) == ClipStyle(IntroTemplate.HOOK_TEXT, intro_text="a")
    assert style.only(PreviewPart.OUTRO) == ClipStyle(
        outro=OutroTemplate.PART_TEASER, outro_text="b"
    )


# -- SafeAreaTest ------------------------------------------------------------------------


def test_a_vertical_frame_keeps_top_and_bottom_free() -> None:
    area = SafeArea.of(1080, 1920, is_vertical=True)
    assert (area.top, area.bottom, area.left, area.right) == (192, 1920 - 384, 86, 1080 - 86)


def test_a_landscape_frame_keeps_a_small_margin() -> None:
    area = SafeArea.of(1920, 1080, is_vertical=False)
    assert (area.left, area.top, area.right, area.bottom) == (96, 54, 1920 - 96, 1080 - 54)


@pytest.mark.parametrize(("width", "height"), [(540, 960), (1080, 1920), (1920, 1080), (720, 720)])
def test_the_safe_area_is_inside_the_frame(width: int, height: int) -> None:
    area = SafeArea.of(width, height, is_vertical=height > width)
    assert area.left >= 0 and area.top >= 0 and area.right <= width and area.bottom <= height
    assert area.width > 0 and area.height > 0


# -- TextFitTest -------------------------------------------------------------------------


def test_text_that_fits_keeps_the_maximum() -> None:
    assert fit_text_size(100, 20, lambda _: True) == 100


def test_text_that_is_too_wide_shrinks() -> None:
    size = fit_text_size(100, 20, lambda value: value <= 64)
    assert size == pytest.approx(64, abs=0.6)
    assert size <= 64


def test_text_never_goes_below_the_minimum() -> None:
    assert fit_text_size(100, 20, lambda _: False) == 20


def test_forty_characters_fit_the_box() -> None:
    size = fit_text_size(150, 20, lambda value: 40 * value * 0.6 <= 1_000)
    assert 40 * size * 0.6 <= 1_000
    assert size > 20


# -- PartNumberingTest -------------------------------------------------------------------


def test_the_first_clip_announces_the_next_part() -> None:
    numbering = PartNumbering.of(1, 4)
    assert (numbering.current, numbering.total, numbering.next) == (1, 4, 2)


def test_the_last_and_a_single_clip_have_no_next_part() -> None:
    assert PartNumbering.of(4, 4).next is None
    assert PartNumbering.of(1, 1).next is None


def test_a_retry_keeps_the_original_numbers() -> None:
    numbering = PartNumbering.of(3, 4)
    assert (numbering.current, numbering.next) == (3, 4)


def test_bad_numbers_are_corrected() -> None:
    assert PartNumbering.of(0, 0) == PartNumbering(1, 1)
    assert PartNumbering.of(5, 2) == PartNumbering(5, 5)


# -- StyleAnimationTest ------------------------------------------------------------------


def test_the_pop_starts_small_overshoots_and_settles() -> None:
    assert pop_scale(0) == pytest.approx(0.6, abs=1e-4)
    assert pop_scale(350) == pytest.approx(1.0, abs=1e-4)
    assert pop_scale(5_000) == pytest.approx(1.0, abs=1e-4)
    assert any(pop_scale(ms) > 1 for ms in range(1, 350))
    assert max(pop_scale(ms) for ms in range(351)) == pytest.approx(pop_max_scale(), abs=1e-4)


def test_the_text_fades_in_and_out() -> None:
    assert text_alpha(0, 2_500) == 0
    assert text_alpha(100, 2_500) == pytest.approx(0.5)
    assert text_alpha(1_000, 2_500) == 1
    assert text_alpha(2_400, 2_500) == pytest.approx(0.5)
    assert text_alpha(2_500, 2_500) == 0
    assert text_alpha(-1, 2_500) == 0


def test_the_zoom_grows_then_holds() -> None:
    assert zoom_scale(0, 1_500) == 1
    assert zoom_scale(750, 1_500) == pytest.approx(1.075)
    assert zoom_scale(1_500, 1_500) == pytest.approx(1.15)
    assert zoom_scale(9_000, 1_500) == pytest.approx(1.15)
    assert zoom_scale(500, 0) == 1


def test_the_fade_in_goes_from_black() -> None:
    assert fade_in_level(0, 700) == 0
    assert fade_in_level(350, 700) == pytest.approx(0.5)
    assert fade_in_level(5_000, 700) == 1


def test_the_fade_out_ends_in_black() -> None:
    assert fade_out_level(1_000, 30_000, 700) == 1
    assert fade_out_level(29_650, 30_000, 700) == pytest.approx(0.5)
    assert fade_out_level(30_000, 30_000, 700) == 0


# -- preview rules -----------------------------------------------------------------------


def test_a_preview_shows_the_first_5_or_the_last_4_seconds() -> None:
    clip = ClipRange(100, 130)
    assert preview_range(clip, PreviewPart.INTRO) == ClipRange(100, 105)
    assert preview_range(clip, PreviewPart.OUTRO) == ClipRange(126, 130)
    short = ClipRange(7, 10)
    assert preview_range(short, PreviewPart.INTRO) == short
    assert preview_range(short, PreviewPart.OUTRO) == short


def test_previews_are_half_size() -> None:
    assert preview_size(OutputMode.FIT_BLUR, 1920, 1080) == (540, 960)
    assert preview_size(OutputMode.ORIGINAL, 1920, 1080) == (960, 540)
    assert preview_size(OutputMode.ORIGINAL, 1080, 1920) == (540, 960)
    assert preview_size(OutputMode.ORIGINAL, 321, 241) == (320, 240)
