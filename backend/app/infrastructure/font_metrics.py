"""Measures the bundled fonts with Pillow (FreeType, the same library FFmpeg draws with)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from app.domain.style_layout import Font

FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def font_path(font: Font) -> Path:
    """The file of a bundled font."""
    return FONTS_DIR / f"{font.value}.ttf"


@lru_cache(maxsize=256)
def _load(font: Font, size: int) -> ImageFont.FreeTypeFont:
    """A font at one size (kept, because fitting a text asks for many sizes)."""
    return ImageFont.truetype(str(font_path(font)), size)


class PillowFontMetrics:
    """Real widths and line heights of the bundled fonts."""

    def width(self, font: Font, text: str, size: int) -> float:
        """Width in pixels of one line of text."""
        return float(_load(font, size).getlength(text))

    def line_height(self, font: Font, size: int) -> float:
        """Ascent plus descent of the font at this size."""
        ascent, descent = _load(font, size).getmetrics()
        return float(ascent + descent)
