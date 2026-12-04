"""What a caption preview shows (port of `CaptionPreview.kt`)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.domain.caption_segmenter import segment
from app.domain.captions import CaptionLine, CaptionWord

# The preview starts this long before the first caption, so the picture is seen first.
LEAD_MS = 500
# How long each word of the sample caption is spoken, and when the sample starts.
SAMPLE_WORD_MS = 450
SAMPLE_START_MS = 300


@dataclass(frozen=True, slots=True)
class CaptionWindow:
    """The part of a clip a preview plays (times in the clip) and its lines, shifted to it."""

    start_ms: int
    end_ms: int
    lines: tuple[CaptionLine, ...]


def sample_lines(text: str) -> list[CaptionLine]:
    """The sample caption shown before any captions exist; empty for blank text."""
    return segment(
        [
            CaptionWord(
                word,
                SAMPLE_START_MS + index * SAMPLE_WORD_MS,
                SAMPLE_START_MS + (index + 1) * SAMPLE_WORD_MS,
            )
            for index, word in enumerate(text.split())
        ]
    )


def shift_lines(
    lines: Sequence[CaptionLine], offset_ms: int, length_ms: int
) -> tuple[CaptionLine, ...]:
    """The lines seen from `offset_ms` on: times counted from there, kept to `length_ms`."""
    shifted: list[CaptionLine] = []
    for line in lines:
        if line.end_ms <= offset_ms or line.start_ms >= offset_ms + length_ms:
            continue
        words = (
            replace(
                word,
                start_ms=max(0, word.start_ms - offset_ms),
                end_ms=max(0, word.end_ms - offset_ms),
            )
            for word in line.words
        )
        shifted.append(CaptionLine(tuple(words)))
    return tuple(shifted)


def caption_window(clip_ms: int, lines: Sequence[CaptionLine], preview_ms: int) -> CaptionWindow:
    """Start shortly before the first caption (or at the clip start), at most `preview_ms` long."""
    offset = 0
    if lines:
        offset = min(max(lines[0].start_ms - LEAD_MS, 0), max(0, clip_ms - 1))
    end = min(clip_ms, offset + preview_ms)
    return CaptionWindow(offset, end, shift_lines(lines, offset, end - offset))
