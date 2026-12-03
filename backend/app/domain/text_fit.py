"""Finds the biggest text size that fits, so long text shrinks (port of `TextFit.kt`)."""

from __future__ import annotations

from collections.abc import Callable

# How close two sizes have to be before the search stops, in pixels.
_SIZE_PRECISION = 0.5


def fit_text_size(max_size: float, min_size: float, fits: Callable[[float], bool]) -> float:
    """The biggest size in [min_size, max_size] that fits; never below `min_size`."""
    if fits(max_size):
        return max_size
    if not fits(min_size):
        return min_size
    low, high = min_size, max_size
    while high - low > _SIZE_PRECISION:
        middle = (low + high) / 2
        if fits(middle):
            low = middle
        else:
            high = middle
    return low
