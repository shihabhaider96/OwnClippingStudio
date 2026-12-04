"""FFmpeg filter graph of a styled clip (pure string building, nothing is run or written here).

The graph reads: framed clip -> zoom -> hook text -> captions -> fades, then the cards are joined
before and after it. Captions are an ASS file burned in by libass, so they never touch the cards.
Every line of words is passed in its own text file and the fonts by plain file name, so no text or
Windows path ever has to be escaped: FFmpeg runs inside the folder that holds those files. All
times come from `StyleTimeline`, all curves from the constants of `style_animation`.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from app.application.job_ports import RenderRequest
from app.domain.caption_pictures import caption_pictures
from app.domain.clip_settings import OutputMode
from app.domain.style_animation import (
    POP_DURATION_MS,
    POP_OVERSHOOT,
    POP_START_SCALE,
    TEXT_FADE_MS,
    ZOOM_END_SCALE,
)
from app.domain.style_layout import (
    Font,
    FontMetrics,
    HookPlan,
    PlacedLine,
    follow_card_lines,
    hook_plan,
    teaser_card_lines,
    title_card_lines,
)
from app.domain.style_timeline import StyleTimeline
from app.domain.template_catalog import IntroTemplate, OutroTemplate
from app.domain.text_script import drawing_pieces, embed_right_to_left
from app.domain.vertical_framing import OUTPUT_HEIGHT, OUTPUT_WIDTH
from app.infrastructure.ass_subtitles import LibassMetrics, build_ass
from app.infrastructure.ffmpeg_commands import build_video_filter

DEFAULT_FRAME_RATE = 30.0
MAX_FRAME_RATE = 60.0
AUDIO_RATE = 48_000
# The brand gradient of the cards, top and bottom (the Android app's colors).
CARD_TOP_RGB = (0x4F, 0x46, 0xE5)
CARD_BOTTOM_RGB = (0x1A, 0x14, 0x66)
TEXT_COLOR = "white"
SHADOW_COLOR = "black@0.8"
# The subtitle file of the captions and the folder with its fonts, inside the folder FFmpeg runs in.
CAPTION_FILE = "captions.ass"
CAPTION_FONT_DIR = "captionfonts"
_CAPTION_FILTER = f"ass={CAPTION_FILE}:fontsdir={CAPTION_FONT_DIR}:shaping=complex"


@dataclass(frozen=True, slots=True)
class StyledGraph:
    """A filter graph and the files it reads from the folder FFmpeg runs in."""

    graph: str
    text_files: dict[str, str]
    fonts: frozenset[Font]
    # The graph's sound output, or `None` to keep the clip's own sound.
    audio_label: str | None
    total_seconds: float
    # The caption file's text, or `None` without captions, and the fonts it uses.
    captions: str | None = None
    caption_fonts: frozenset[Font] = frozenset()


class _Texts:
    """Collects the text files and fonts the graph refers to."""

    def __init__(self, metrics: FontMetrics) -> None:
        """Start with nothing; `metrics` places the pieces of a line that is drawn in two."""
        self._metrics = metrics
        self.files: dict[str, str] = {}
        self.fonts: set[Font] = set()

    def draw(self, line: PlacedLine, color: str, top: int) -> str:
        """The `drawtext` filters of one line, centred sideways with its line box at `top`."""
        pieces = drawing_pieces(line.text)
        if len(pieces) == 1:
            text = embed_right_to_left(line.text) if line.right_to_left else line.text
            return self._drawtext(line, text, color, "(w-text_w)/2", top)
        widths = [self._metrics.width(line.font, piece, line.size) for piece in pieces]
        filters: list[str] = []
        offset = 0.0
        for piece, width in zip(pieces, widths, strict=True):
            x = f"(w-{sum(widths):.2f})/2+{offset:.2f}"
            filters.append(self._drawtext(line, piece, color, x, top))
            offset += width
        return ",".join(filters)

    def _drawtext(self, line: PlacedLine, text: str, color: str, x: str, top: int) -> str:
        """One `drawtext` filter; the words go into their own text file."""
        name = f"line{len(self.files)}.txt"
        self.files[name] = text
        self.fonts.add(line.font)
        return (
            f"drawtext=fontfile={line.font.value}.ttf:textfile={name}:expansion=none:"
            f"fontsize={line.size}:fontcolor={color}:x='{x}':y={top}:y_align=font"
        )


def output_size(request: RenderRequest) -> tuple[int, int]:
    """The size of the finished picture."""
    if request.output_size is not None:
        return request.output_size
    if request.mode is OutputMode.ORIGINAL:
        return request.source_width // 2 * 2, request.source_height // 2 * 2
    return OUTPUT_WIDTH, OUTPUT_HEIGHT


def frame_rate(request: RenderRequest) -> float:
    """The clip's own frame rate (cards and animations use it too), kept within reason."""
    rate = request.frame_rate or DEFAULT_FRAME_RATE
    return round(min(max(rate, 1.0), MAX_FRAME_RATE), 3)


def pop_expression() -> str:
    """`style_animation.pop_scale` as an FFmpeg expression of the time `t` in seconds."""
    shifted = f"(clip(t/{POP_DURATION_MS / 1000:g},0,1)-1)"
    eased = f"(1+{POP_OVERSHOOT + 1:g}*pow({shifted},3)+{POP_OVERSHOOT:g}*pow({shifted},2))"
    return f"({POP_START_SCALE:g}+{1 - POP_START_SCALE:g}*{eased})"


def zoom_filter(window_seconds: float, rate: float) -> str:
    """The punch-in: the picture's corners move inwards until the zoom ends, then stay.

    `perspective` interpolates between pixels, so the slow zoom does not judder the way
    whole-pixel cropping would. It only counts frames (`in`), hence the frame rate.
    """
    frames = max(window_seconds * rate, 1.0)
    scale = f"(1+{ZOOM_END_SCALE - 1:g}*min(in/{frames:g},1))"
    left, top = f"W/2*(1-1/{scale})", f"H/2*(1-1/{scale})"
    right, bottom = f"W-{left}", f"H-{top}"
    corners = (
        f"x0='{left}':y0='{top}':x1='{right}':y1='{top}':"
        f"x2='{left}':y2='{bottom}':x3='{right}':y3='{bottom}'"
    )
    return f"perspective={corners}:sense=source:interpolation=linear:eval=frame"


def _still(seconds: float, rate: float) -> str:
    """Repeat the one drawn picture for `seconds`: the text is drawn once, not on every frame."""
    return f"loop=loop=-1:size=1,setpts=N/({rate:g}*TB),trim=duration={seconds:.3f}"


def _hook_layer(plan: HookPlan, seconds: float, rate: float, texts: _Texts) -> str:
    """The animated hook text on a transparent layer: soft shadow, pop-in, fade in and out."""
    shadows = [texts.draw(line, SHADOW_COLOR, line.top + plan.shadow_offset) for line in plan.lines]
    faces = [texts.draw(line, TEXT_COLOR, line.top) for line in plan.lines]
    fade = min(TEXT_FADE_MS / 1000, seconds / 2)
    scale = pop_expression()
    return ",".join(
        [
            f"color=c=black@0.0:s={plan.layer_width}x{plan.layer_height}:r={rate:g}",
            "format=rgba",
            "trim=end_frame=1",
            *shadows,
            f"gblur=sigma={plan.shadow_radius / 2:g}",
            *faces,
            _still(seconds, rate),
            f"fade=t=in:st=0:d={fade:.3f}:alpha=1",
            f"fade=t=out:st={seconds - fade:.3f}:d={fade:.3f}:alpha=1",
            f"scale=w='max(2,trunc(iw*{scale}))':h='max(2,trunc(ih*{scale}))':eval=frame[hook]",
        ]
    )


def _card(
    lines: tuple[PlacedLine, ...],
    size: tuple[int, int],
    seconds: float,
    rate: float,
    texts: _Texts,
    label: str,
) -> str:
    """A still card: the brand gradient with centred text."""
    channels = ":".join(
        f"{name}='lerp({top},{bottom},Y/H)'"
        for name, top, bottom in zip("rgb", CARD_TOP_RGB, CARD_BOTTOM_RGB, strict=True)
    )
    return ",".join(
        [
            f"color=c=black:s={size[0]}x{size[1]}:r={rate:g}",
            "trim=end_frame=1",
            "format=gbrp",
            f"geq={channels}",
            *[texts.draw(line, TEXT_COLOR, line.top) for line in lines],
            "format=yuv420p",
            _still(seconds, rate),
            f"setsar=1[{label}v]",
        ]
    )


def _silence(seconds: float, label: str) -> str:
    """Silent stereo sound, so the sound stays continuous over the cards."""
    return f"anullsrc=r={AUDIO_RATE}:cl=stereo,atrim=duration={seconds:.3f}[{label}]"


def _card_lines(
    request: RenderRequest, size: tuple[int, int], metrics: FontMetrics
) -> tuple[tuple[PlacedLine, ...] | None, tuple[PlacedLine, ...] | None]:
    """The words of the intro card and of the outro card (`None` = no card)."""
    style = request.style
    width, height = size
    intro: tuple[PlacedLine, ...] | None = None
    outro: tuple[PlacedLine, ...] | None = None
    if style.intro is IntroTemplate.TITLE_CARD:
        intro = title_card_lines(style.intro_text, width, height, metrics)
    if style.outro is OutroTemplate.FOLLOW_FOR_MORE:
        outro = follow_card_lines(style.outro_text, width, height, metrics)
    elif style.outro is OutroTemplate.PART_TEASER:
        outro = teaser_card_lines(style.outro_text, request.numbering, width, height, metrics)
    return intro, outro


def _clip_chains(
    request: RenderRequest,
    timeline: StyleTimeline,
    label: str,
    metrics: FontMetrics,
    texts: _Texts,
    has_captions: bool,
) -> list[str]:
    """The clip itself: framing, zoom, hook text, captions and fades, ending in `[label]`."""
    style = request.style
    size = output_size(request)
    rate = frame_rate(request)
    intro_window = timeline.intro_window_ms / 1000
    outro_window = timeline.outro_window_ms / 1000
    # The size is spelled out, because the cards must be exactly as big as the clip.
    framing = build_video_filter(replace(request, output_size=size))
    source = "[srcv]" if request.cold_open is not None else "[0:v:0]"
    picture = [f"{source}{framing}", f"fps={rate:g}", "setsar=1", "format=yuv420p"]
    if style.intro is IntroTemplate.ZOOM_PUNCH_IN:
        picture.append(zoom_filter(intro_window, rate))
    # Captions come after the zoom (they must not grow with it) and fade with the picture.
    fades: list[str] = [_CAPTION_FILTER] if has_captions else []
    if style.intro is IntroTemplate.FADE_IN:
        fades.append(f"fade=t=in:st=0:d={intro_window:.3f}")
    if style.outro is OutroTemplate.FADE_OUT:
        start = request.length - outro_window
        fades.append(f"fade=t=out:st={start:.3f}:d={outro_window:.3f}")
    fades.append("format=yuv420p")
    if style.intro is not IntroTemplate.HOOK_TEXT:
        return [",".join([*picture, *fades]) + f"[{label}]"]
    plan = hook_plan(style.intro_text, size[0], size[1], metrics)
    overlay = (
        f"[base][hook]overlay=x='(W-w)/2':y='{plan.center_y}-h/2':eof_action=pass:"
        f"enable='lt(t,{intro_window:.3f})'"
    )
    return [
        ",".join(picture) + "[base]",
        _hook_layer(plan, intro_window, rate, texts),
        ",".join([overlay, *fades]) + f"[{label}]",
    ]


def _join_cold_open(request: RenderRequest) -> str:
    """The cold open (input 0) and the clip (input 1) as one source, `[srcv]` and `[srca]`.

    Both are cut to the same frame rate and sound format first, so they join without a gap.
    """
    rate = frame_rate(request)
    chains: list[str] = []
    pads = ""
    for number in (0, 1):
        chains.append(f"[{number}:v:0]fps={rate:g},setpts=PTS-STARTPTS[in{number}v]")
        pads += f"[in{number}v]"
        if request.has_audio:
            chains.append(
                f"[{number}:a:0]aformat=sample_rates={AUDIO_RATE}:channel_layouts=stereo,"
                f"asetpts=PTS-STARTPTS[in{number}a]"
            )
            pads += f"[in{number}a]"
    sound = 1 if request.has_audio else 0
    outputs = "[srcv][srca]" if sound else "[srcv]"
    chains.append(f"{pads}concat=n=2:v=1:a={sound}{outputs}")
    return ";".join(chains)


def _captions(
    request: RenderRequest, timeline: StyleTimeline, metrics: FontMetrics
) -> tuple[str, frozenset[Font]] | None:
    """The caption file of the clip and its fonts, or `None` when there is nothing to show."""
    settings = request.style.captions
    size = output_size(request)
    hook = timeline.intro_window_ms if request.style.intro is IntroTemplate.HOOK_TEXT else 0
    libass = LibassMetrics(metrics)
    pictures = caption_pictures(
        request.captions, settings, size, round(request.length * 1000), hook, libass
    )
    return build_ass(pictures, size, settings, libass) if pictures else None


def build_styled_graph(request: RenderRequest, metrics: FontMetrics) -> StyledGraph:
    """The whole `-filter_complex` graph of a styled clip, ending in `[outv]`."""
    size = output_size(request)
    rate = frame_rate(request)
    timeline = StyleTimeline.of(request.style, round(request.length * 1000))
    texts = _Texts(metrics)
    intro_lines, outro_lines = _card_lines(request, size, metrics)
    has_cards = intro_lines is not None or outro_lines is not None
    captions = _captions(request, timeline, metrics)
    opening = request.cold_open is not None
    chains = [_join_cold_open(request)] if opening else []
    chains += _clip_chains(
        request,
        timeline,
        "mainv" if has_cards else "outv",
        metrics,
        texts,
        captions is not None,
    )
    audio_label = "[srca]" if opening and request.has_audio else None
    if has_cards:
        if request.has_audio:
            sound = "[srca]" if opening else "[0:a:0]"
            chains.append(
                f"{sound}aformat=sample_rates={AUDIO_RATE}:channel_layouts=stereo,"
                f"atrim=duration={request.length:.3f}[maina]"
            )
        else:
            chains.append(_silence(request.length, "maina"))
        segments: list[str] = []
        for lines, milliseconds, label in (
            (intro_lines, timeline.intro_card_ms, "intro"),
            (None, 0, "main"),
            (outro_lines, timeline.outro_card_ms, "outro"),
        ):
            if lines is not None:
                seconds = milliseconds / 1000
                chains.append(_card(lines, size, seconds, rate, texts, label))
                chains.append(_silence(seconds, f"{label}a"))
            if lines is not None or label == "main":
                segments.append(f"[{label}v][{label}a]")
        chains.append(f"{''.join(segments)}concat=n={len(segments)}:v=1:a=1[outv][outa]")
        audio_label = "[outa]"
    return StyledGraph(
        ";".join(chains),
        texts.files,
        frozenset(texts.fonts),
        audio_label,
        timeline.total_ms / 1000,
        captions[0] if captions else None,
        captions[1] if captions else frozenset(),
    )
