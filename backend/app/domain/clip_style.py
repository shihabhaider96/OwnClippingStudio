"""The look of every clip of a request (port of `ClipStyle.kt`; captions come with Task 8)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum

from app.domain.template_catalog import MAX_TEXT_LENGTH, IntroTemplate, OutroTemplate


class StyleErrorCode(StrEnum):
    """Why a style or a preview was refused. The frontend maps each code to a friendly message."""

    NO_SOURCE = "no_source"
    NO_SETTINGS = "no_settings"
    TEXT_TOO_LONG = "text_too_long"
    NOTHING_TO_PREVIEW = "nothing_to_preview"
    PREVIEW_NOT_FOUND = "preview_not_found"


class StyleError(Exception):
    """A style problem with a stable code and a technical detail."""

    def __init__(self, code: StyleErrorCode, detail: str = "") -> None:
        """Store the code and the technical detail."""
        super().__init__(detail or code.value)
        self.code = code
        self.detail = detail


class PreviewPart(StrEnum):
    """Which end of the first clip a preview shows."""

    INTRO = "intro"
    OUTRO = "outro"


@dataclass(frozen=True, slots=True)
class ClipStyle:
    """An intro and an outro template and their texts; blank text means the default text."""

    intro: IntroTemplate = IntroTemplate.NONE
    outro: OutroTemplate = OutroTemplate.NONE
    intro_text: str = ""
    outro_text: str = ""

    @property
    def is_none(self) -> bool:
        """True when the style changes nothing."""
        return self.intro is IntroTemplate.NONE and self.outro is OutroTemplate.NONE

    def has_template(self, part: PreviewPart) -> bool:
        """True when that end of the clip has a template, so there is something to preview."""
        if part is PreviewPart.INTRO:
            return self.intro is not IntroTemplate.NONE
        return self.outro is not OutroTemplate.NONE

    def only(self, part: PreviewPart) -> ClipStyle:
        """Only the half a preview is about, so the intro preview is not cluttered by the outro."""
        if part is PreviewPart.INTRO:
            return replace(self, outro=OutroTemplate.NONE, outro_text="")
        return replace(self, intro=IntroTemplate.NONE, intro_text="")


def validate_style(style: ClipStyle) -> None:
    """Refuse texts longer than a template can take.

    The limit also applies while a template without a text field is chosen, because the typed
    text is kept for when the person switches back.

    Raises:
        StyleError: `TEXT_TOO_LONG`.
    """
    for text in (style.intro_text, style.outro_text):
        if len(text) > MAX_TEXT_LENGTH:
            raise StyleError(StyleErrorCode.TEXT_TOO_LONG, str(len(text)))
