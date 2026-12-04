"""The caption choices of a request (port of `CaptionSettings.kt`)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class CaptionTemplate(StrEnum):
    """How captions look; `NONE` (the default) means no captions."""

    NONE = "none"
    CLASSIC = "classic"
    BOLD_POP = "bold_pop"
    WORD_HIGHLIGHT = "word_highlight"
    BOXED = "boxed"


class CaptionPosition(StrEnum):
    """Where captions sit inside the safe area."""

    BOTTOM = "bottom"
    MIDDLE = "middle"


class CaptionSize(StrEnum):
    """How big captions are."""

    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class CaptionHighlight(StrEnum):
    """The color of the word being spoken."""

    YELLOW = "yellow"
    GREEN = "green"
    PINK = "pink"
    BRAND = "brand"


class CaptionSource(StrEnum):
    """Where the words come from: speech-to-text, or typed by the person."""

    AUTO = "auto"
    OWN = "own"


class CaptionLanguage(StrEnum):
    """The spoken language for speech-to-text."""

    AUTO = "auto"
    ENGLISH = "en"
    URDU = "ur"
    HINDI = "hi"
    ARABIC = "ar"
    SPANISH = "es"
    FRENCH = "fr"
    GERMAN = "de"
    TURKISH = "tr"

    @property
    def code(self) -> str | None:
        """The Whisper language code, or `None` to detect it."""
        return None if self is CaptionLanguage.AUTO else self.value


class CaptionQuality(StrEnum):
    """Which speech model writes the captions: speed against accuracy."""

    # The "base" model.
    FAST = "fast"
    # The "small" model: clearly better for Urdu and Hindi, about three times slower.
    BETTER = "better"


@dataclass(frozen=True, slots=True)
class CaptionSettings:
    """Everything chosen for captions."""

    template: CaptionTemplate = CaptionTemplate.NONE
    position: CaptionPosition = CaptionPosition.BOTTOM
    size: CaptionSize = CaptionSize.MEDIUM
    highlight: CaptionHighlight = CaptionHighlight.YELLOW
    source: CaptionSource = CaptionSource.AUTO
    language: CaptionLanguage = CaptionLanguage.AUTO
    save_subtitle_file: bool = False
    quality: CaptionQuality = CaptionQuality.FAST

    @property
    def is_on(self) -> bool:
        """True when captions are drawn into the clips."""
        return self.template is not CaptionTemplate.NONE
