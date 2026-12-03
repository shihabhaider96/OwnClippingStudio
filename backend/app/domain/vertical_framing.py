"""Pure math for turning a landscape frame into a vertical 9:16 clip.

Ported from the Android app's `VerticalFraming.kt` (see CLAUDE.md "Reference implementation") with
the same rules and test cases. Positions are fractions of the frame width (0 = left edge, 1 = right
edge); the crop *offset* is -1 (far left) to 1 (far right).
"""

from __future__ import annotations

ASPECT_RATIO = 9 / 16
OUTPUT_WIDTH = 1080
OUTPUT_HEIGHT = 1920
# How blurry the background of "Fit with blur" is (Gaussian sigma in output pixels).
BLUR_SIGMA = 20

# A source this close to 9:16 (or taller) counts as already vertical.
_ASPECT_TOLERANCE = 0.01
_CENTER = 0.5


def is_already_vertical(width: int, height: int) -> bool:
    """True for 9:16 or taller; false when the size is unknown."""
    return width > 0 and height > 0 and width / height <= ASPECT_RATIO + _ASPECT_TOLERANCE


def crop_window_fraction(width: int, height: int) -> float:
    """How much of the source width a 9:16 window shows (a 16:9 frame shows 31.6 %).

    Returns 1 when the size is unknown.
    """
    if width <= 0 or height <= 0:
        return 1.0
    return min(1.0, max(0.0, ASPECT_RATIO * height / width))


def clamp_center(center: float, window_fraction: float) -> float:
    """Keep a window centre so the whole window stays inside the frame."""
    half = window_fraction / 2
    return min(max(center, half), 1 - half)


def offset_shift(window_fraction: float, offset: float) -> float:
    """Turn the person's crop position (-1..1) into a shift of the window centre.

    -1 and 1 move the window to the very edge of the frame.
    """
    return min(max(offset, -1.0), 1.0) * (1 - window_fraction) / 2


def window_center(subject_center: float | None, window_fraction: float, offset: float) -> float:
    """Where the window sits: on the speaker when known, else in the middle, plus the offset.

    The result is kept inside the frame.
    """
    base = _CENTER if subject_center is None else subject_center
    return clamp_center(base + offset_shift(window_fraction, offset), window_fraction)


def fixed_crop_center(window_fraction: float, offset: float) -> float:
    """The window centre of a crop that never moves."""
    return window_center(None, window_fraction, offset)


def position_to_offset(position: int) -> float:
    """Convert the screen's 0..100 slider (50 = middle) to the -1..1 offset used above."""
    return (min(max(position, 0), 100) - 50) / 50
