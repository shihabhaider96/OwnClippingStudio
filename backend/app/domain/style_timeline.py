"""The timing of a styled clip, in milliseconds (port of `StyleTimeline.kt`)."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.clip_style import ClipStyle
from app.domain.template_catalog import TemplateKind, TemplateSpec, intro_spec, outro_spec


@dataclass(frozen=True, slots=True)
class StyleTimeline:
    """Lengths of the cards around a clip and of the effect windows inside it (0 = none)."""

    clip_ms: int
    intro_card_ms: int
    outro_card_ms: int
    intro_window_ms: int
    outro_window_ms: int

    @property
    def total_ms(self) -> int:
        """Length of the finished clip: intro card, clip and outro card."""
        return self.intro_card_ms + self.clip_ms + self.outro_card_ms

    @classmethod
    def of(cls, style: ClipStyle, clip_ms: int) -> StyleTimeline:
        """Work out the timing of one clip.

        Effects never take more than half of a clip each, so a short clip still shows its own
        picture between the intro and the outro.
        """
        intro = intro_spec(style.intro)
        outro = outro_spec(style.outro)
        half = clip_ms // 2
        return cls(
            clip_ms=clip_ms,
            intro_card_ms=_card_ms(intro),
            outro_card_ms=_card_ms(outro),
            intro_window_ms=_window_ms(intro, half),
            outro_window_ms=_window_ms(outro, half),
        )


def finished_length_ms(
    style: ClipStyle, clip_seconds: float, cold_open_seconds: float = 0.0
) -> int:
    """Length of the finished file: the clip, the cold open in front of it and the style's cards.

    The same sum the renderer uses, so a result card can show the real length.
    """
    return StyleTimeline.of(style, round((clip_seconds + cold_open_seconds) * 1000)).total_ms


def _card_ms(spec: TemplateSpec) -> int:
    """How much a template adds to the length."""
    return spec.duration_ms if spec.kind is TemplateKind.CARD else 0


def _window_ms(spec: TemplateSpec, half_clip_ms: int) -> int:
    """How long a template works inside the clip."""
    return 0 if spec.kind is TemplateKind.CARD else min(spec.duration_ms, half_clip_ms)
