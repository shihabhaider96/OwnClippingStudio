"""Writes captions as an ASS subtitle file for libass (pure string building).

libass shapes and orders the text itself (HarfBuzz and FriBidi), so Urdu and Hindi need none of
the `drawtext` workarounds: each row only gets a direction mark, so that a row of an Urdu line
that begins with an English word still reads right to left.

libass sizes a font by its Windows line box (`usWinAscent + usWinDescent`), not by its em square,
which is what the rest of the app measures with. `LibassMetrics` and `_font_size` convert.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence
from functools import lru_cache
from itertools import pairwise

from app.domain.caption_pictures import BOX_PADDING_SHARE, CaptionPicture
from app.domain.caption_settings import CaptionHighlight, CaptionSettings, CaptionTemplate
from app.domain.style_animation import POP_DURATION_MS, pop_scale
from app.domain.style_layout import Font, FontMetrics
from app.infrastructure.font_metrics import font_path

# Colors burned into the video (the Android app's `colors.xml`), as red, green, blue.
TEXT_RGB = (0xFF, 0xFF, 0xFF)
OUTLINE_RGB = (0x00, 0x00, 0x00)
BOX_RGB = (0x00, 0x00, 0x00)
# How solid the box behind boxed captions is, out of 255.
BOX_OPACITY = 0xB3
HIGHLIGHT_RGB = {
    CaptionHighlight.YELLOW: (0xFF, 0xD9, 0x3D),
    CaptionHighlight.GREEN: (0x4A, 0xDE, 0x80),
    CaptionHighlight.PINK: (0xFF, 0x5C, 0xA8),
    CaptionHighlight.BRAND: (0x8B, 0x85, 0xFF),
}
# Outline width and box corner radius, as shares of the text size.
_OUTLINE_SHARE = 0.07
_CORNER_SHARE = 0.4
# Control point distance that makes a cubic curve look like a quarter circle.
_ARC = 0.5523
# The moments (ms) the pop-in curve is sampled at; libass moves straight between them.
_POP_STEPS = (0, 70, 140, 210, 280, POP_DURATION_MS)

_RIGHT_TO_LEFT_MARK = "‏"
_LEFT_TO_RIGHT_MARK = "‎"
# Stops libass from reading a typed backslash as the start of a command.
_WORD_JOINER = "⁠"
# Family name and weight of every bundled font, as written inside the font files.
_FAMILIES = {
    Font.ANTON: ("Anton", 0),
    Font.POPPINS: ("Poppins", -1),
    Font.BEBAS: ("Bebas Neue", 0),
    Font.NASKH: ("Noto Naskh Arabic", -1),
    Font.DEVANAGARI: ("Noto Sans Devanagari", -1),
}


@lru_cache(maxsize=len(Font))
def line_ratio(font: Font) -> float:
    """The font's Windows line height as a share of its em square."""
    data = font_path(font).read_bytes()
    (count,) = struct.unpack_from(">H", data, 4)
    tables = {
        data[12 + 16 * index : 16 + 16 * index]: struct.unpack_from(">I", data, 20 + 16 * index)[0]
        for index in range(count)
    }
    (units,) = struct.unpack_from(">H", data, tables[b"head"] + 18)
    ascent, descent = struct.unpack_from(">HH", data, tables[b"OS/2"] + 74)
    return float((ascent + descent) / units)


class LibassMetrics:
    """The app's font widths with the line heights libass uses."""

    def __init__(self, metrics: FontMetrics) -> None:
        """Wrap the measurements of the bundled fonts."""
        self._metrics = metrics

    def width(self, font: Font, text: str, size: int) -> float:
        """Width in pixels of one line of text."""
        return self._metrics.width(font, text, size)

    def line_height(self, font: Font, size: int) -> float:
        """Height of one row as libass lays it out."""
        return size * line_ratio(font)


def ass_color(rgb: tuple[int, int, int]) -> str:
    """A color the way ASS writes it: blue, green, red."""
    red, green, blue = rgb
    return f"&H{blue:02X}{green:02X}{red:02X}&"


def ass_time(ms: int) -> str:
    """A time as `H:MM:SS.cc`."""
    hundredths = max(ms, 0) // 10
    hours, rest = divmod(hundredths, 360_000)
    minutes, rest = divmod(rest, 6_000)
    seconds, cents = divmod(rest, 100)
    return f"{hours}:{minutes:02}:{seconds:02}.{cents:02}"


def escape_text(text: str) -> str:
    """Typed words shown as they are: braces and backslashes are not commands."""
    return text.replace("\\", "\\" + _WORD_JOINER).replace("{", "\\{").replace("}", "\\}")


def _font_size(picture: CaptionPicture) -> float:
    """The ASS size that draws letters as big as they were measured."""
    return picture.block.size * line_ratio(picture.block.font)


def _text(picture: CaptionPicture, highlight: tuple[int, int, int]) -> str:
    """The rows of a picture, with the spoken word colored."""
    mark = _RIGHT_TO_LEFT_MARK if picture.block.right_to_left else _LEFT_TO_RIGHT_MARK
    rows = []
    for pieces in picture.rows():
        rows.append(
            mark
            + "".join(
                f"{{\\1c{ass_color(highlight)}}}{escape_text(text)}{{\\1c{ass_color(TEXT_RGB)}}}"
                if marked
                else escape_text(text)
                for text, marked in pieces
            )
        )
    return "\\N".join(rows)


def _pop() -> str:
    """The pop-in: scale steps following the same curve as the hook text."""
    first = round(pop_scale(_POP_STEPS[0]) * 100)
    tags = [f"\\fscx{first}\\fscy{first}"]
    for start, end in pairwise(_POP_STEPS):
        scale = round(pop_scale(end) * 100, 1)
        tags.append(f"\\t({start},{end},\\fscx{scale}\\fscy{scale})")
    return "".join(tags)


def _rounded_box(width: float, height: float, radius: float) -> str:
    """The drawing commands of a rounded rectangle with its top left corner at 0,0."""
    r = min(radius, width / 2, height / 2)
    c = r * (1 - _ARC)
    right, bottom = width, height
    points: list[tuple[str, list[tuple[float, float]]]] = [
        ("m", [(r, 0)]),
        ("l", [(right - r, 0)]),
        ("b", [(right - c, 0), (right, c), (right, r)]),
        ("l", [(right, bottom - r)]),
        ("b", [(right, bottom - c), (right - c, bottom), (right - r, bottom)]),
        ("l", [(r, bottom)]),
        ("b", [(c, bottom), (0, bottom - c), (0, bottom - r)]),
        ("l", [(0, r)]),
        ("b", [(0, c), (c, 0), (r, 0)]),
    ]
    return " ".join(
        f"{command} " + " ".join(f"{round(x)} {round(y)}" for x, y in group)
        for command, group in points
    )


def _box_event(picture: CaptionPicture, metrics: FontMetrics) -> str:
    """The rounded box behind a boxed caption, never larger than the caption area."""
    size = picture.block.size
    padding = size * BOX_PADDING_SHARE
    widest = max(metrics.width(picture.block.font, line, size) for line in picture.block.lines)
    area = picture.box.area
    width = min(widest + 2 * padding, area.width)
    height = min(picture.block.height + 2 * padding, area.height)
    left = area.left + (area.width - width) / 2
    top = area.top + (area.height - height) / 2
    tags = (
        f"{{\\an7\\pos({left:.1f},{top:.1f})\\bord0\\shad0\\1c{ass_color(BOX_RGB)}"
        f"\\1a&H{255 - BOX_OPACITY:02X}&\\p1}}"
    )
    return _event(0, picture, tags + _rounded_box(width, height, size * _CORNER_SHARE) + "{\\p0}")


def _text_event(picture: CaptionPicture, settings: CaptionSettings) -> str:
    """The words of a picture, centred in the caption area."""
    area = picture.box.area
    boxed = settings.template is CaptionTemplate.BOXED
    outline = 0.0 if boxed else picture.block.size * _OUTLINE_SHARE
    tags = (
        f"{{\\an5\\pos({area.left + area.width / 2:.1f},{area.top + area.height / 2:.1f})"
        f"\\fs{_font_size(picture):.2f}\\bord{outline:.2f}{_pop() if picture.pops else ''}}}"
    )
    return _event(1, picture, tags + _text(picture, HIGHLIGHT_RGB[settings.highlight]))


def _event(layer: int, picture: CaptionPicture, text: str) -> str:
    """One `Dialogue` line."""
    return (
        f"Dialogue: {layer},{ass_time(picture.start_ms)},{ass_time(picture.end_ms)},"
        f"{picture.block.font.value},,0,0,0,,{text}"
    )


def ass_style(font: Font) -> str:
    """The named style of one font: white text, black outline, no shadow."""
    family, bold = _FAMILIES[font]
    white, black = ass_color(TEXT_RGB), ass_color(OUTLINE_RGB)
    # Encoding -1 lets libass find the text direction from the text itself.
    return (
        f"Style: {font.value},{family},48,{white},{white},{black},{black},{bold},0,0,0,"
        "100,100,0,0,1,0,0,5,0,0,0,-1"
    )


def build_ass(
    pictures: Sequence[CaptionPicture],
    size: tuple[int, int],
    settings: CaptionSettings,
    metrics: FontMetrics,
) -> tuple[str, frozenset[Font]]:
    """The whole subtitle file for a video of `size`, and the fonts it needs."""
    fonts = frozenset(picture.block.font for picture in pictures)
    events: list[str] = []
    for picture in pictures:
        if settings.template is CaptionTemplate.BOXED:
            events.append(_box_event(picture, metrics))
        events.append(_text_event(picture, settings))
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {size[0]}",
        f"PlayResY: {size[1]}",
        # Rows are wrapped by the app, which also keeps them inside the safe area.
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        *[ass_style(font) for font in sorted(fonts)],
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *events,
        "",
    ]
    return "\n".join(lines), fonts
