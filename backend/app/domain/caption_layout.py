"""Safe-area layout of captions (port of `CaptionLayout.kt`)."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.caption_settings import CaptionPosition, CaptionSize
from app.domain.safe_area import SafeArea

# The caption box is this share of the safe height: enough for two rows of the biggest text.
_BOX_HEIGHT_SHARE = 0.26
# The biggest text size per choice, as a share of the frame width.
_SIZES = {CaptionSize.SMALL: 0.055, CaptionSize.MEDIUM: 0.07, CaptionSize.LARGE: 0.09}
# Text never gets smaller than this share of the biggest size (it wraps instead).
_MIN_SIZE_SHARE = 0.6


@dataclass(frozen=True, slots=True)
class CaptionBox:
    """Where captions are drawn and the text sizes allowed there, in pixels of the output frame."""

    area: SafeArea
    max_text_size: float
    min_text_size: float


def caption_box(
    width: int, height: int, position: CaptionPosition, size: CaptionSize
) -> CaptionBox:
    """The box at the bottom of the safe area or in its middle; always inside the safe area."""
    safe = SafeArea.of(width, height, is_vertical=height > width)
    box_height = int(safe.height * _BOX_HEIGHT_SHARE)
    if position is CaptionPosition.BOTTOM:
        top = safe.bottom - box_height
    else:
        top = safe.top + (safe.height - box_height) // 2
    biggest = width * _SIZES[size]
    area = SafeArea(safe.left, top, safe.right, top + box_height)
    return CaptionBox(area, biggest, biggest * _MIN_SIZE_SHARE)


def effective_position(
    position: CaptionPosition, time_ms: int, hook_window_ms: int
) -> CaptionPosition:
    """Middle captions move to the bottom while the hook text is shown, so the two never overlap."""
    if position is CaptionPosition.MIDDLE and time_ms < hook_window_ms:
        return CaptionPosition.BOTTOM
    return position
