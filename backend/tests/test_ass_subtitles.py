"""Captions as timed pictures, the ASS file for libass and their place in the filter graph."""

from dataclasses import replace

import pytest

from app.domain.caption_layout import caption_box
from app.domain.caption_pictures import CaptionPicture, caption_pictures
from app.domain.caption_settings import (
    CaptionHighlight,
    CaptionPosition,
    CaptionSettings,
    CaptionSize,
    CaptionTemplate,
)
from app.domain.captions import CaptionLine, CaptionWord
from app.domain.clip_settings import ClipRange
from app.domain.clip_style import ClipStyle, PreviewPart
from app.domain.style_animation import pop_max_scale
from app.domain.style_layout import Font, hook_plan
from app.domain.style_preview import preview_plan
from app.domain.template_catalog import IntroTemplate, OutroTemplate
from app.infrastructure.ass_subtitles import LibassMetrics, build_ass, escape_text, line_ratio
from app.infrastructure.ffmpeg_style import build_styled_graph
from app.infrastructure.font_metrics import BundledFontMetrics
from tests.test_ffmpeg_style import request
from tests.test_style_layout import FRAMES, TEXTS, FakeMetrics

SIZE = (1080, 1920)
URDU = "یہ ویڈیو ضرور دیکھیں"
HINDI = "हिन्दी की किताब पढ़ें"


def spoken(text: str, start: int = 1000, each: int = 400) -> CaptionLine:
    """A caption line whose words follow each other evenly."""
    return CaptionLine(
        tuple(
            CaptionWord(word, start + i * each, start + (i + 1) * each)
            for i, word in enumerate(text.split())
        )
    )


def settings(template: CaptionTemplate, **changes: object) -> CaptionSettings:
    """Caption settings of one look, with changes."""
    return replace(CaptionSettings(template=template), **changes)  # type: ignore[arg-type]


def pictures(
    lines: list[CaptionLine],
    chosen: CaptionSettings,
    size: tuple[int, int] = SIZE,
    hook_ms: int = 0,
) -> list[CaptionPicture]:
    """What is on screen for these lines."""
    metrics = LibassMetrics(BundledFontMetrics())
    return caption_pictures(lines, chosen, size, 30000, hook_ms, metrics)


def ass(lines: list[CaptionLine], chosen: CaptionSettings, hook_ms: int = 0) -> str:
    """The subtitle document for these lines."""
    metrics = LibassMetrics(BundledFontMetrics())
    return build_ass(pictures(lines, chosen, hook_ms=hook_ms), SIZE, chosen, metrics)[0]


def events(document: str) -> list[str]:
    """The dialogue lines of a document."""
    return [line for line in document.splitlines() if line.startswith("Dialogue:")]


def test_no_template_means_no_pictures() -> None:
    assert pictures([spoken("hello")], CaptionSettings()) == []


def test_classic_shows_each_line_for_its_time_with_a_black_outline() -> None:
    document = ass([spoken("hello world")], settings(CaptionTemplate.CLASSIC))
    assert "PlayResX: 1080" in document and "PlayResY: 1920" in document
    assert "Style: poppins_bold,Poppins,48,&HFFFFFF&" in document
    (event,) = events(document)
    assert event.startswith("Dialogue: 1,0:00:01.00,0:00:01.80,poppins_bold,")
    assert "\\an5\\pos(540.0," in event and "\\bord" in event
    assert event.endswith("\u200ehello world")
    assert "\\fscx" not in event


def test_bold_pop_uses_anton_three_words_at_a_time_and_pops() -> None:
    shown = ass([spoken("one two three four five")], settings(CaptionTemplate.BOLD_POP))
    first, second = events(shown)
    assert "anton_regular" in first and "\\fscx60\\fscy60\\t(0,70," in first
    assert first.endswith("one two three") and second.endswith("four five")


def test_word_highlight_colors_only_the_word_being_spoken() -> None:
    chosen = settings(CaptionTemplate.WORD_HIGHLIGHT, highlight=CaptionHighlight.YELLOW)
    first, second = events(ass([spoken("good morning")], chosen))
    yellow, white = "{\\1c&H3DD9FF&}", "{\\1c&HFFFFFF&}"
    assert first.endswith(f"\u200e{yellow}good{white} morning")
    assert second.endswith(f"\u200egood {yellow}morning{white}")
    assert "0:00:01.00,0:00:01.40" in first and "0:00:01.40,0:00:01.80" in second


def test_boxed_draws_a_rounded_box_under_the_words_without_outline() -> None:
    box, text = events(ass([spoken("hello")], settings(CaptionTemplate.BOXED)))
    assert box.startswith("Dialogue: 0,") and "\\p1}m " in box and "\\1a&H4C&" in box
    assert text.startswith("Dialogue: 1,") and "\\bord0.00" in text


@pytest.mark.parametrize(
    ("text", "font", "family"),
    [(URDU, Font.NASKH, "Noto Naskh Arabic"), (HINDI, Font.DEVANAGARI, "Noto Sans Devanagari")],
)
def test_urdu_and_hindi_use_their_own_fonts(text: str, font: Font, family: str) -> None:
    metrics = LibassMetrics(BundledFontMetrics())
    for template in (CaptionTemplate.CLASSIC, CaptionTemplate.BOLD_POP):
        chosen = settings(template)
        document, fonts = build_ass(pictures([spoken(text)], chosen), SIZE, chosen, metrics)
        assert fonts == {font}
        assert f"Style: {font.value},{family}," in document
        assert document.rstrip().splitlines()[-1].count("\u200f") >= 1 or font is Font.DEVANAGARI


def rows_of(event: str) -> list[str]:
    """The text rows of one dialogue line."""
    return event.split("}", 1)[1].split("\\N")


def test_rows_read_in_the_direction_of_their_whole_line() -> None:
    (event,) = events(ass([spoken(f"{URDU} WWW")], settings(CaptionTemplate.CLASSIC)))
    assert all(row.startswith("\u200f") for row in rows_of(event))
    # A "bold pop" group that begins with an English word still belongs to its Urdu sentence.
    popped = events(ass([spoken("یہ ہے نیا WhatsApp گروپ")], settings(CaptionTemplate.BOLD_POP)))
    assert len(popped) == 2
    assert all(row.startswith("\u200f") for event in popped for row in rows_of(event))
    (english,) = events(ass([spoken("say سلام")], settings(CaptionTemplate.CLASSIC)))
    assert all(row.startswith("\u200e") for row in rows_of(english))


def test_the_font_size_is_converted_to_libass_units() -> None:
    chosen = settings(CaptionTemplate.CLASSIC)
    (picture,) = pictures([spoken("hi")], chosen)
    (event,) = events(ass([spoken("hi")], chosen))
    assert f"\\fs{picture.block.size * line_ratio(Font.POPPINS):.2f}" in event
    assert line_ratio(Font.POPPINS) == pytest.approx(1.762)


def test_typed_braces_and_backslashes_are_words_not_commands() -> None:
    assert escape_text("{a} \\N") == "\\{a\\} \\⁠N"


@pytest.mark.parametrize(("width", "height"), FRAMES)
@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("template", [t for t in CaptionTemplate if t is not CaptionTemplate.NONE])
def test_captions_never_leave_their_box(
    width: int, height: int, text: str, template: CaptionTemplate
) -> None:
    chosen = settings(template, size=CaptionSize.LARGE)
    metrics = LibassMetrics(BundledFontMetrics())
    grow = pop_max_scale() if template is CaptionTemplate.BOLD_POP else 1.0
    for picture in pictures([spoken(text)], chosen, (width, height)):
        block, area = picture.block, picture.box.area
        widest = max(metrics.width(block.font, row, block.size) for row in block.lines)
        assert widest * grow <= area.width
        assert block.height * grow <= area.height
        assert "".join(block.lines).replace(" ", "") == "".join(picture.words)


@pytest.mark.parametrize(("width", "height"), FRAMES)
@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("position", list(CaptionPosition))
def test_captions_never_overlap_the_hook_text(
    width: int, height: int, text: str, position: CaptionPosition
) -> None:
    plan = hook_plan(text, width, height, BundledFontMetrics())
    padding = plan.lines[0].top
    hook_bottom = plan.center_y + (plan.layer_height - 2 * padding) * pop_max_scale() / 2
    chosen = settings(CaptionTemplate.CLASSIC, position=position, size=CaptionSize.LARGE)
    for picture in pictures([spoken(text, 0, 200)], chosen, (width, height), hook_ms=2500):
        if picture.start_ms < 2500:
            assert picture.box.area.top >= hook_bottom


def test_middle_captions_jump_back_up_when_the_hook_ends() -> None:
    chosen = settings(CaptionTemplate.CLASSIC, position=CaptionPosition.MIDDLE)
    first, second = pictures([spoken("a b", 2000, 600)], chosen, hook_ms=2500)
    assert (first.end_ms, second.start_ms) == (2500, 2500)
    assert first.box == caption_box(*SIZE, CaptionPosition.BOTTOM, CaptionSize.MEDIUM)
    assert second.box.area.top < first.box.area.top


def test_captions_are_never_on_screen_twice_and_stay_inside_the_clip() -> None:
    chosen = settings(CaptionTemplate.CLASSIC)
    shown = pictures([spoken("long line", 0, 2000), spoken("next", 1000)], chosen)
    assert shown[0].end_ms == shown[1].start_ms
    assert pictures([spoken("late", 30000)], chosen) == []


def test_the_graph_burns_captions_on_the_clip_only() -> None:
    style = ClipStyle(
        IntroTemplate.TITLE_CARD,
        OutroTemplate.FADE_OUT,
        captions=settings(CaptionTemplate.CLASSIC),
    )
    styled = build_styled_graph(
        replace(request(style), captions=(spoken("hello"),)), BundledFontMetrics()
    )
    assert styled.captions is not None and styled.caption_fonts == {Font.POPPINS}
    assert styled.graph.count("ass=captions.ass:fontsdir=captionfonts") == 1
    main = next(chain for chain in styled.graph.split(";") if chain.endswith("[mainv]"))
    assert main.index("ass=") < main.index("fade=t=out")


def test_captions_come_after_the_hook_text() -> None:
    style = ClipStyle(IntroTemplate.HOOK_TEXT, captions=settings(CaptionTemplate.CLASSIC))
    styled = build_styled_graph(replace(request(style), captions=(spoken("hi"),)), FakeMetrics())
    assert styled.graph.index("overlay=") < styled.graph.index("ass=")


def test_a_clip_without_lines_gets_no_caption_filter() -> None:
    style = ClipStyle(captions=settings(CaptionTemplate.CLASSIC))
    styled = build_styled_graph(request(style), FakeMetrics())
    assert styled.captions is None and "ass=" not in styled.graph


def test_captions_alone_make_a_style_and_stay_in_every_preview() -> None:
    style = ClipStyle(captions=settings(CaptionTemplate.BOXED))
    assert not style.is_none and style.has_template(PreviewPart.CAPTIONS)
    assert not style.has_template(PreviewPart.INTRO)
    assert style.only(PreviewPart.OUTRO).captions == style.captions


def test_each_preview_gets_the_captions_of_its_seconds() -> None:
    clip = ClipRange(60, 90)
    lines = [spoken("start", 500), spoken("end", 27000)]
    window, shown = preview_plan(clip, PreviewPart.OUTRO, lines, "sample")
    assert window == ClipRange(86, 90) and [item.start_ms for item in shown] == [1000]
    window, shown = preview_plan(clip, PreviewPart.CAPTIONS, [spoken("late", 9800)], "sample")
    assert window == ClipRange(69, 74) and shown[0].start_ms == 800
    window, shown = preview_plan(clip, PreviewPart.CAPTIONS, [], "Your captions")
    assert window.start == 60 and shown[0].text == "Your captions"
    assert preview_plan(clip, PreviewPart.INTRO, [], "sample")[1] == ()
