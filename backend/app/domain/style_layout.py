"""Where the words of the templates go: wrapping, shrinking and positions inside the safe area.

Pure Python: the widths of the letters come in through `FontMetrics`, so the rules are tested
without fonts. The sizes and positions follow the Android app's `StyleBitmapRenderer.kt`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.domain.part_numbering import PartNumbering
from app.domain.safe_area import SafeArea
from app.domain.style_animation import pop_max_scale
from app.domain.template_texts import (
    DEFAULT_FOLLOW,
    DEFAULT_HOOK,
    DEFAULT_TITLE,
    PART_OF,
    TEASER_HEADLINE,
)
from app.domain.text_fit import fit_text_size
from app.domain.text_script import Script, can_split, dominant_script, is_right_to_left

# Biggest hook text and card title, and the smallest text of any template (shares of the width).
HOOK_MAX_SIZE = 0.14
CARD_MAX_SIZE = 0.11
MIN_SIZE = 0.045
# Where the hook text's centre sits inside the safe area, from its top.
HOOK_POSITION = 0.30
# Share of the safe height the teaser headline may use; the rest is for the part line.
HEADLINE_HEIGHT_SHARE = 0.6
PART_LINE_SCALE = 0.8
# Hook text shadow (blur radius, downward offset) and the room around it, as shares of the width.
SHADOW_RADIUS = 0.012
SHADOW_OFFSET = 0.006
HOOK_PADDING = 0.03
# FFmpeg shapes text a little differently from the measurement, so a line keeps this much spare.
_WIDTH_SLACK = 1.02


class Font(StrEnum):
    """The bundled fonts (SIL Open Font License, see LICENSES.md)."""

    ANTON = "anton_regular"
    POPPINS = "poppins_bold"
    BEBAS = "bebas_neue_regular"
    NASKH = "noto_naskh_arabic_bold"
    DEVANAGARI = "noto_sans_devanagari_bold"


# The fonts that replace a template's Latin font for text in another script.
_SCRIPT_FONTS = {Script.ARABIC: Font.NASKH, Script.DEVANAGARI: Font.DEVANAGARI}


def font_for(text: str, latin_font: Font) -> Font:
    """The font that can draw `text`: the template's own one for Latin text."""
    return _SCRIPT_FONTS.get(dominant_script(text), latin_font)


class FontMetrics(Protocol):
    """Measures text of a bundled font."""

    def width(self, font: Font, text: str, size: int) -> float:
        """Width in pixels of one line of text at a font size."""

    def line_height(self, font: Font, size: int) -> float:
        """Height of one line (ascent plus descent) at a font size."""


@dataclass(frozen=True, slots=True)
class TextBlock:
    """A text wrapped into lines at one size."""

    font: Font
    size: int
    lines: tuple[str, ...]
    line_height: int
    right_to_left: bool = False

    @property
    def height(self) -> int:
        """Height of all lines together."""
        return self.line_height * len(self.lines)


@dataclass(frozen=True, slots=True)
class PlacedLine:
    """One line of text; `top` is the top of the font's line box. Lines are centred sideways."""

    font: Font
    size: int
    text: str
    top: int
    # The line belongs to a right-to-left text (Urdu); `text` itself stays in typing order.
    right_to_left: bool = False


@dataclass(frozen=True, slots=True)
class HookPlan:
    """The hook text on its own transparent layer, which is animated and laid over the clip."""

    layer_width: int
    layer_height: int
    center_y: int
    lines: tuple[PlacedLine, ...]
    shadow_radius: float
    shadow_offset: int


def clean_text(text: str) -> str:
    """One run of words: line breaks and repeated spaces become single spaces."""
    return " ".join(text.split())


def wrap_text(
    text: str, font: Font, size: int, width: int, metrics: FontMetrics, *, break_words: bool
) -> tuple[str, ...] | None:
    """Wrap at spaces into lines no wider than `width`.

    A word that is wider than a whole line is split into pieces when `break_words` is true;
    otherwise the answer is `None`, which tells the caller to try a smaller size first.
    """

    def fits(line: str) -> bool:
        """True when the line is narrow enough."""
        return metrics.width(font, line, size) * _WIDTH_SLACK <= width

    lines: list[str] = []
    current = ""
    for word in clean_text(text).split(" "):
        candidate = f"{current} {word}" if current else word
        if fits(candidate):
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        if fits(current):
            continue
        if not break_words:
            return None
        while len(current) > 1 and not fits(current):
            cuts = [cut for cut in range(len(current) - 1, 0, -1) if can_split(current, cut)]
            if not cuts:
                break
            cut = next((cut for cut in cuts if fits(current[:cut])), cuts[-1])
            lines.append(current[:cut])
            current = current[cut:]
    if current:
        lines.append(current)
    return tuple(lines)


def fit_block(
    text: str,
    font: Font,
    box_width: int,
    box_height: int,
    max_size: float,
    min_size: float,
    metrics: FontMetrics,
) -> TextBlock:
    """Lay text out at the biggest size that fits the box without splitting words.

    `font` is the template's font; Urdu and Hindi text is measured and drawn with its own.

    At the smallest size a very long word is split instead. Should even that be too tall (an
    unusually flat frame), the text keeps shrinking: text is never cut off.
    """
    font = font_for(text, font)
    right_to_left = is_right_to_left(text)

    def block(size: int, *, break_words: bool) -> TextBlock | None:
        """The text wrapped at this size, or `None` when a word would have to be split."""
        lines = wrap_text(text, font, size, box_width, metrics, break_words=break_words)
        if lines is None:
            return None
        line_height = math.ceil(metrics.line_height(font, size))
        return TextBlock(font, size, lines, line_height, right_to_left)

    def fits(size: float) -> bool:
        """True when the whole text fits the box at this size without splitting words."""
        candidate = block(max(1, int(size)), break_words=False)
        return candidate is not None and candidate.height <= box_height

    size = max(1, int(fit_text_size(max_size, min_size, fits)))
    chosen = block(size, break_words=True)
    assert chosen is not None
    while chosen.height > box_height and size > 1:
        size -= 1
        smaller = block(size, break_words=True)
        assert smaller is not None
        chosen = smaller
    return chosen


def _place(block: TextBlock, top: int) -> tuple[PlacedLine, ...]:
    """The lines of a block, one under another from `top`."""
    return tuple(
        PlacedLine(
            block.font, block.size, line, top + index * block.line_height, block.right_to_left
        )
        for index, line in enumerate(block.lines)
    )


def _safe_area(width: int, height: int) -> SafeArea:
    """The safe area of an output frame."""
    return SafeArea.of(width, height, is_vertical=height > width)


def hook_plan(text: str, width: int, height: int, metrics: FontMetrics) -> HookPlan:
    """The hook text: bold, a bit above the middle, inside the safe area even at its largest."""
    safe = _safe_area(width, height)
    center_y = safe.top + int(safe.height * HOOK_POSITION)
    grow = pop_max_scale()
    box_width = int(safe.width / grow)
    box_height = int(2 * min(center_y - safe.top, safe.bottom - center_y) / grow)
    block = fit_block(
        clean_text(text) or DEFAULT_HOOK,
        Font.ANTON,
        box_width,
        box_height,
        width * HOOK_MAX_SIZE,
        width * MIN_SIZE,
        metrics,
    )
    padding = int(width * HOOK_PADDING)
    return HookPlan(
        layer_width=box_width + 2 * padding,
        layer_height=block.height + 2 * padding,
        center_y=center_y,
        lines=_place(block, padding),
        shadow_radius=width * SHADOW_RADIUS,
        shadow_offset=max(1, round(width * SHADOW_OFFSET)),
    )


def _centered_card(
    text: str, font: Font, width: int, height: int, metrics: FontMetrics
) -> tuple[PlacedLine, ...]:
    """One text in the middle of the safe area."""
    safe = _safe_area(width, height)
    block = fit_block(
        text,
        font,
        safe.width,
        safe.height,
        width * CARD_MAX_SIZE,
        width * MIN_SIZE,
        metrics,
    )
    return _place(block, safe.top + (safe.height - block.height) // 2)


def title_card_lines(
    text: str, width: int, height: int, metrics: FontMetrics
) -> tuple[PlacedLine, ...]:
    """The title card."""
    return _centered_card(clean_text(text) or DEFAULT_TITLE, Font.POPPINS, width, height, metrics)


def follow_card_lines(
    text: str, width: int, height: int, metrics: FontMetrics
) -> tuple[PlacedLine, ...]:
    """The "Follow for more" card."""
    return _centered_card(clean_text(text) or DEFAULT_FOLLOW, Font.POPPINS, width, height, metrics)


def teaser_card_lines(
    text: str, numbering: PartNumbering, width: int, height: int, metrics: FontMetrics
) -> tuple[PlacedLine, ...]:
    """The "Part 2 teaser" card: a headline above "Part 1 of 4".

    The headline is the person's text, or "Part 2 is coming". The last clip has no next part, so
    it only shows "Part 4 of 4".
    """
    part_line = PART_OF.format(current=numbering.current, total=numbering.total)
    if numbering.next is None:
        return _centered_card(part_line, Font.BEBAS, width, height, metrics)
    headline = clean_text(text) or TEASER_HEADLINE.format(next=numbering.next)
    safe = _safe_area(width, height)
    smallest = width * MIN_SIZE
    top_block = fit_block(
        headline,
        Font.POPPINS,
        safe.width,
        int(safe.height * HEADLINE_HEIGHT_SHARE),
        width * CARD_MAX_SIZE,
        smallest,
        metrics,
    )
    bottom_block = fit_block(
        part_line,
        Font.BEBAS,
        safe.width,
        safe.height - top_block.height,
        width * CARD_MAX_SIZE * PART_LINE_SCALE,
        smallest,
        metrics,
    )
    top = safe.top + (safe.height - top_block.height - bottom_block.height) // 2
    return _place(top_block, top) + _place(bottom_block, top + top_block.height)
