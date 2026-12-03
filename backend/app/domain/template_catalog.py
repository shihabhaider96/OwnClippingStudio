"""The single list of intro and outro templates and settings (port of `TemplateCatalog.kt`)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

MAX_TEXT_LENGTH = 40
# The preview plays this much from the start of the first clip (intro) or before its end (outro).
INTRO_PREVIEW_MS = 5_000
OUTRO_PREVIEW_MS = 4_000


class IntroTemplate(StrEnum):
    """What happens in the first seconds of every clip."""

    NONE = "none"
    HOOK_TEXT = "hook_text"
    TITLE_CARD = "title_card"
    ZOOM_PUNCH_IN = "zoom_punch_in"
    FADE_IN = "fade_in"


class OutroTemplate(StrEnum):
    """What happens in the last seconds of every clip."""

    NONE = "none"
    FOLLOW_FOR_MORE = "follow_for_more"
    PART_TEASER = "part_teaser"
    FADE_OUT = "fade_out"


class TemplateKind(StrEnum):
    """How a template changes the clip."""

    # Text drawn over the clip for a few seconds.
    OVERLAY = "overlay"
    # A separate card before or after the clip; the result gets longer.
    CARD = "card"
    # A time-based change of the picture itself (zoom, fade).
    EFFECT = "effect"


@dataclass(frozen=True, slots=True)
class TemplateSpec:
    """What a template needs: its kind, how long it lasts and how much text it takes."""

    kind: TemplateKind
    duration_ms: int
    max_text_length: int = 0

    @property
    def has_text(self) -> bool:
        """True when the person can type the template's text."""
        return self.max_text_length > 0


_NONE = TemplateSpec(TemplateKind.EFFECT, 0)

_INTROS: dict[IntroTemplate, TemplateSpec] = {
    IntroTemplate.NONE: _NONE,
    IntroTemplate.HOOK_TEXT: TemplateSpec(TemplateKind.OVERLAY, 2_500, MAX_TEXT_LENGTH),
    IntroTemplate.TITLE_CARD: TemplateSpec(TemplateKind.CARD, 1_500, MAX_TEXT_LENGTH),
    IntroTemplate.ZOOM_PUNCH_IN: TemplateSpec(TemplateKind.EFFECT, 1_500),
    IntroTemplate.FADE_IN: TemplateSpec(TemplateKind.EFFECT, 700),
}

_OUTROS: dict[OutroTemplate, TemplateSpec] = {
    OutroTemplate.NONE: _NONE,
    OutroTemplate.FOLLOW_FOR_MORE: TemplateSpec(TemplateKind.CARD, 2_500, MAX_TEXT_LENGTH),
    OutroTemplate.PART_TEASER: TemplateSpec(TemplateKind.CARD, 2_500, MAX_TEXT_LENGTH),
    OutroTemplate.FADE_OUT: TemplateSpec(TemplateKind.EFFECT, 700),
}


def intro_spec(template: IntroTemplate) -> TemplateSpec:
    """The settings of an intro template."""
    return _INTROS[template]


def outro_spec(template: OutroTemplate) -> TemplateSpec:
    """The settings of an outro template."""
    return _OUTROS[template]
