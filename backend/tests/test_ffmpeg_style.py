"""The filter graph and command of styled clips (pure string building)."""

import math
from dataclasses import replace
from pathlib import Path

import pytest

from app.application.job_ports import RenderRequest
from app.domain.clip_settings import OutputMode
from app.domain.clip_style import ClipStyle
from app.domain.part_numbering import PartNumbering
from app.domain.style_animation import pop_scale
from app.domain.style_layout import Font
from app.domain.template_catalog import IntroTemplate, OutroTemplate
from app.infrastructure.ffmpeg_commands import build_styled_command
from app.infrastructure.ffmpeg_style import build_styled_graph, frame_rate, pop_expression
from tests.test_style_layout import FakeMetrics


def request(style: ClipStyle, mode: OutputMode = OutputMode.FIT_BLUR) -> RenderRequest:
    """A render request for a styled clip."""
    return RenderRequest(
        input_path=Path("in.mp4"),
        output_path=Path("out.mp4.part"),
        start_offset=3.0,
        length=30.0,
        mode=mode,
        source_width=1920,
        source_height=1080,
        crop_path=None,
        position_offset=0.0,
        style=style,
        numbering=PartNumbering(2, 5),
        frame_rate=30000 / 1001,
    )


def graph_of(style: ClipStyle, **changes: object) -> str:
    """The filter graph for a style."""
    return build_styled_graph(replace(request(style), **changes), FakeMetrics()).graph  # type: ignore[arg-type]


def test_fades_use_the_template_windows_and_keep_the_sound() -> None:
    styled = build_styled_graph(
        request(ClipStyle(IntroTemplate.FADE_IN, OutroTemplate.FADE_OUT)), FakeMetrics()
    )
    assert "fade=t=in:st=0:d=0.700" in styled.graph
    assert "fade=t=out:st=29.300:d=0.700" in styled.graph
    assert "concat" not in styled.graph
    assert styled.graph.endswith("[outv]")
    assert styled.audio_label is None
    assert styled.total_seconds == 30.0
    assert styled.text_files == {} and styled.fonts == frozenset()


def test_the_zoom_reaches_its_end_after_the_window_and_holds() -> None:
    graph = graph_of(ClipStyle(IntroTemplate.ZOOM_PUNCH_IN), frame_rate=30.0)
    assert "perspective=" in graph
    assert "(1+0.15*min(in/45,1))" in graph
    assert "eval=frame" in graph


def test_the_hook_is_a_transparent_animated_layer() -> None:
    styled = build_styled_graph(
        request(ClipStyle(IntroTemplate.HOOK_TEXT, intro_text="Hi")), FakeMetrics()
    )
    assert "color=c=black@0.0" in styled.graph
    assert "enable='lt(t,2.500)'" in styled.graph
    assert "fade=t=in:st=0:d=0.200:alpha=1" in styled.graph
    assert "fade=t=out:st=2.300:d=0.200:alpha=1" in styled.graph
    assert "overlay=x='(W-w)/2'" in styled.graph
    assert styled.fonts == {Font.ANTON}
    assert list(styled.text_files.values()) == ["Hi", "Hi"]  # shadow and face
    assert "Hi" not in styled.graph  # words are only ever in the text files


def test_awkward_words_never_reach_the_filter_graph() -> None:
    nasty = "50% off: it's [now];, \\o/ %{pts}"
    styled = build_styled_graph(
        request(ClipStyle(IntroTemplate.TITLE_CARD, intro_text=nasty)), FakeMetrics()
    )
    assert "off" not in styled.graph
    assert "expansion=none" in styled.graph
    assert " ".join(styled.text_files.values()) == nasty


def test_cards_are_joined_before_and_after_the_clip_with_silence() -> None:
    styled = build_styled_graph(
        request(ClipStyle(IntroTemplate.TITLE_CARD, OutroTemplate.PART_TEASER)), FakeMetrics()
    )
    assert styled.graph.endswith(
        "[introv][introa][mainv][maina][outrov][outroa]concat=n=3:v=1:a=1[outv][outa]"
    )
    assert "trim=duration=1.500" in styled.graph and "trim=duration=2.500" in styled.graph
    assert "[0:a:0]aformat=sample_rates=48000:channel_layouts=stereo" in styled.graph
    assert styled.audio_label == "[outa]"
    assert styled.total_seconds == 34.0
    assert styled.fonts == {Font.POPPINS, Font.BEBAS}
    assert "Part 2 of 5" in " ".join(styled.text_files.values())


@pytest.mark.parametrize(
    ("style", "order"),
    [
        (ClipStyle(IntroTemplate.TITLE_CARD), "[introv][introa][mainv][maina]concat=n=2"),
        (
            ClipStyle(outro=OutroTemplate.FOLLOW_FOR_MORE),
            "[mainv][maina][outrov][outroa]concat=n=2",
        ),
    ],
)
def test_a_single_card_goes_on_its_side(style: ClipStyle, order: str) -> None:
    assert order in graph_of(style)


def test_a_clip_without_sound_gets_silence() -> None:
    graph = graph_of(ClipStyle(outro=OutroTemplate.FOLLOW_FOR_MORE), has_audio=False)
    assert "[0:a" not in graph
    assert "anullsrc=r=48000:cl=stereo,atrim=duration=30.000[maina]" in graph


def test_the_cards_are_as_big_as_the_clip_in_every_format() -> None:
    graph = graph_of(ClipStyle(IntroTemplate.TITLE_CARD), mode=OutputMode.ORIGINAL)
    assert "[0:v:0]scale=1920:1080," in graph
    assert "color=c=black:s=1920x1080" in graph
    preview = graph_of(ClipStyle(IntroTemplate.TITLE_CARD), output_size=(540, 960))
    assert "color=c=black:s=540x960" in preview
    assert "scale=540:960[blurred]" in preview


def test_the_frame_rate_is_kept_within_reason() -> None:
    base = request(ClipStyle())
    assert frame_rate(base) == 29.97
    assert frame_rate(replace(base, frame_rate=None)) == 30.0
    assert frame_rate(replace(base, frame_rate=1000.0)) == 60.0


@pytest.mark.parametrize("milliseconds", [0, 100, 205, 350, 2000])
def test_the_pop_expression_is_the_same_curve_as_the_domain(milliseconds: int) -> None:
    names = {"clip": lambda v, low, high: min(max(v, low), high), "pow": math.pow}
    value = eval(pop_expression(), {"__builtins__": {}}, {**names, "t": milliseconds / 1000})
    assert value == pytest.approx(pop_scale(milliseconds), abs=1e-4)


def test_the_styled_command_cuts_on_the_input_side() -> None:
    command = build_styled_command(
        request(ClipStyle()), "graph.filter", graph_is_file=True, audio_label="[outa]"
    )
    source = command.index("-i")
    assert command.index("-t") < source and command.index("-ss") < source
    assert command[command.index("-/filter_complex") + 1] == "graph.filter"
    assert command[command.index("-map") + 1] == "[outv]"
    assert "[outa]" in command
    plain = build_styled_command(request(ClipStyle()), "x", graph_is_file=False, audio_label=None)
    assert "0:a:0?" in plain and "-filter_complex" in plain


def test_a_draft_is_encoded_quickly() -> None:
    draft = replace(request(ClipStyle()), draft=True)
    command = build_styled_command(draft, "x", graph_is_file=False, audio_label=None)
    assert command[command.index("-preset") + 1] == "ultrafast"
