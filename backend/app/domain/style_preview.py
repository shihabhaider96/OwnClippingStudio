"""Rules of the style preview: which seconds of the first clip, its captions, and the size."""

from __future__ import annotations

from collections.abc import Sequence

from app.domain.caption_preview import caption_window, sample_lines, shift_lines
from app.domain.captions import CaptionLine
from app.domain.clip_settings import ClipRange, OutputMode
from app.domain.clip_style import PreviewPart
from app.domain.template_catalog import INTRO_PREVIEW_MS, OUTRO_PREVIEW_MS
from app.domain.vertical_framing import OUTPUT_HEIGHT, OUTPUT_WIDTH

# A preview is half the size of a finished clip: its shorter side is at most this.
PREVIEW_SHORT_SIDE = 540


def preview_range(clip: ClipRange, part: PreviewPart) -> ClipRange:
    """The first 5 s (intro) or last 4 s (outro) of a clip, never longer than the clip."""
    if part is PreviewPart.INTRO:
        return ClipRange(clip.start, min(clip.end, clip.start + INTRO_PREVIEW_MS // 1000))
    return ClipRange(max(clip.start, clip.end - OUTRO_PREVIEW_MS // 1000), clip.end)


def preview_plan(
    clip: ClipRange, part: PreviewPart, lines: Sequence[CaptionLine], sample: str
) -> tuple[ClipRange, tuple[CaptionLine, ...]]:
    """The seconds a preview plays and the captions in them (times from the preview's start).

    The caption preview starts shortly before the first line; while the clip has no lines yet it
    shows `sample` instead, so the look can be chosen first.
    """
    if part is PreviewPart.CAPTIONS:
        shown = list(lines) or sample_lines(sample)
        found = caption_window(clip.length * 1000, shown, INTRO_PREVIEW_MS)
        start = clip.start + found.start_ms // 1000
        window = ClipRange(start, min(clip.end, start + INTRO_PREVIEW_MS // 1000))
    else:
        shown = list(lines)
        window = preview_range(clip, part)
    offset = (window.start - clip.start) * 1000
    return window, shift_lines(shown, offset, window.length * 1000)


def preview_size(mode: OutputMode, source_width: int, source_height: int) -> tuple[int, int]:
    """540x960 for the vertical formats; "Original" keeps its shape, scaled down evenly."""
    if mode.is_vertical:
        return OUTPUT_WIDTH // 2, OUTPUT_HEIGHT // 2
    scale = min(1.0, PREVIEW_SHORT_SIDE / min(source_width, source_height))
    return _even(source_width * scale), _even(source_height * scale)


def _even(value: float) -> int:
    """The nearest even number of at least 2 (video encoders need even sizes)."""
    return max(2, round(value / 2) * 2)
