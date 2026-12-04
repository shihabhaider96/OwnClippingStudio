"""The look of every clip of a request (port of `ClipStyle.kt`)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum

from app.domain.caption_settings import CaptionSettings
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
    """Which part of the first clip a preview shows."""

    INTRO = "intro"
    OUTRO = "outro"
    CAPTIONS = "captions"


@dataclass(frozen=True, slots=True)
class ClipStyle:
    """Intro and outro templates with their texts (blank means the default), and the captions."""

    intro: IntroTemplate = IntroTemplate.NONE
    outro: OutroTemplate = OutroTemplate.NONE
    intro_text: str = ""
    outro_text: str = ""
    captions: CaptionSettings = field(default_factory=CaptionSettings)
    # Only for clips made from found moments: "Hook text" shows each moment's own hook line,
    ai_hook: bool = True
    # and the moment's most striking line is played first.
    cold_open: bool = False

    @property
    def is_none(self) -> bool:
        """True when the style changes nothing."""
        return (
            self.intro is IntroTemplate.NONE
            and self.outro is OutroTemplate.NONE
            and not self.captions.is_on
        )

    def uses_moment_hooks(self) -> bool:
        """True when each clip made from a moment shows that moment's hook line."""
        return self.ai_hook and self.intro is IntroTemplate.HOOK_TEXT

    def has_template(self, part: PreviewPart) -> bool:
        """True when that part has something chosen, so there is something to preview."""
        if part is PreviewPart.INTRO:
            return self.intro is not IntroTemplate.NONE or self.cold_open
        if part is PreviewPart.OUTRO:
            return self.outro is not OutroTemplate.NONE
        return self.captions.is_on

    def only(self, part: PreviewPart) -> ClipStyle:
        """Only what a preview is about, so the intro preview is not cluttered by the outro.

        Captions stay in every preview, because they are on screen the whole clip.
        """
        style = self
        if part is not PreviewPart.INTRO:
            style = replace(style, intro=IntroTemplate.NONE, intro_text="")
        if part is not PreviewPart.OUTRO:
            style = replace(style, outro=OutroTemplate.NONE, outro_text="")
        return style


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
