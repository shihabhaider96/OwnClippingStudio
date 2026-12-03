"""Time-based animation curves of the templates (port of `StyleAnimation.kt`).

FFmpeg draws the animations from expressions built with these same constants
(`infrastructure/ffmpeg_style.py`); the functions here are the specification and are tested.
"""

from __future__ import annotations

POP_START_SCALE = 0.6
POP_DURATION_MS = 350
# The usual "back" easing constant: how much the pop-in overshoots.
POP_OVERSHOOT = 1.70158
TEXT_FADE_MS = 200
ZOOM_END_SCALE = 1.15


def _clamp01(value: float) -> float:
    """Limit a value to 0..1."""
    return min(max(value, 0.0), 1.0)


def pop_scale(time_ms: float) -> float:
    """Scale of the hook text while it pops in: starts small, overshoots a little, settles at 1."""
    shifted = _clamp01(time_ms / POP_DURATION_MS) - 1.0
    eased = 1.0 + (POP_OVERSHOOT + 1.0) * shifted**3 + POP_OVERSHOOT * shifted**2
    return POP_START_SCALE + (1.0 - POP_START_SCALE) * eased


def pop_max_scale() -> float:
    """The largest scale the pop-in reaches; text is fitted so that even then it is not cut."""
    peak = -2.0 * POP_OVERSHOOT / (3.0 * (POP_OVERSHOOT + 1.0))
    return pop_scale((peak + 1.0) * POP_DURATION_MS)


def text_alpha(time_ms: float, window_ms: float) -> float:
    """Opacity of the hook text: fades in, stays, fades out; 0 outside its window."""
    if time_ms < 0 or time_ms >= window_ms:
        return 0.0
    return min(1.0, time_ms / TEXT_FADE_MS, (window_ms - time_ms) / TEXT_FADE_MS)


def zoom_scale(time_ms: float, window_ms: float) -> float:
    """Zoom of the punch-in: grows from 1 to `ZOOM_END_SCALE` over the window, then holds."""
    if window_ms <= 0:
        return 1.0
    return 1.0 + (ZOOM_END_SCALE - 1.0) * _clamp01(time_ms / window_ms)


def fade_in_level(time_ms: float, window_ms: float) -> float:
    """Brightness during a fade from black at the start."""
    return 1.0 if window_ms <= 0 else _clamp01(time_ms / window_ms)


def fade_out_level(time_ms: float, clip_ms: float, window_ms: float) -> float:
    """Brightness during a fade to black that ends exactly at the end of the clip."""
    return 1.0 if window_ms <= 0 else _clamp01((clip_ms - time_ms) / window_ms)
