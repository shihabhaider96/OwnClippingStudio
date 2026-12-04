"""Measures the bundled fonts the way FFmpeg draws them.

Latin fonts are measured with Pillow (FreeType). Urdu and Hindi letters change shape and join, so
their widths come from HarfBuzz, the shaping engine FFmpeg's `drawtext` uses.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import uharfbuzz as hb
from PIL import ImageFont

from app.domain.style_layout import Font
from app.domain.text_script import script_runs

FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
_SHAPED_FONTS = (Font.NASKH, Font.DEVANAGARI)


def font_path(font: Font) -> Path:
    """The file of a bundled font."""
    return FONTS_DIR / f"{font.value}.ttf"


@lru_cache(maxsize=256)
def _load(font: Font, size: int) -> ImageFont.FreeTypeFont:
    """A font at one size (kept, because fitting a text asks for many sizes)."""
    return ImageFont.truetype(str(font_path(font)), size)


@lru_cache(maxsize=len(_SHAPED_FONTS))
def _shaper(font: Font) -> tuple[hb.Font, int]:
    """The HarfBuzz font and its units per em."""
    face = hb.Face(hb.Blob.from_file_path(str(font_path(font))))
    return hb.Font(face), face.upem


def shape(font: Font, text: str) -> hb.Buffer:
    """Shape a text of one script: the glyphs HarfBuzz picks and where they go."""
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(_shaper(font)[0], buffer)
    return buffer


class BundledFontMetrics:
    """Real widths and line heights of the bundled fonts."""

    def width(self, font: Font, text: str, size: int) -> float:
        """Width in pixels of one line of text."""
        if font not in _SHAPED_FONTS:
            return float(_load(font, size).getlength(text))
        units = sum(
            position.x_advance
            for _, run in script_runs(text)
            for position in shape(font, run).glyph_positions
        )
        return float(units * size / _shaper(font)[1])

    def line_height(self, font: Font, size: int) -> float:
        """Ascent plus descent of the font at this size."""
        ascent, descent = _load(font, size).getmetrics()
        return float(ascent + descent)
