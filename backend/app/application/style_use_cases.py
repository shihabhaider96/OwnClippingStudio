"""Use cases of the Style step: read and save the style, and ask for a preview."""

from __future__ import annotations

from app.application.caption_ports import CaptionRepository
from app.application.caption_use_cases import usable_captions
from app.application.job_ports import AppSettingsRepository
from app.application.moment_ports import MomentRepository
from app.application.moment_use_cases import clip_extras
from app.application.preview_ports import ClipSettingsRepository
from app.application.source_ports import SourceRepository
from app.application.style_ports import StyleRepository
from app.application.style_preview import PreviewRequest, PreviewState, StylePreviewService
from app.domain.bad_words import mask_lines
from app.domain.captions import video_key
from app.domain.clip_settings import clips_of, whole_seconds
from app.domain.clip_style import ClipStyle, PreviewPart, StyleError, StyleErrorCode, validate_style
from app.domain.source import Source


def _clippable_source(repository: SourceRepository) -> Source:
    """The current source, which must exist and be ready for clipping."""
    source = repository.current()
    if source is None or not source.is_clippable or not source.duration_seconds:
        raise StyleError(StyleErrorCode.NO_SOURCE)
    return source


class GetStyle:
    """Return the style of the current video."""

    def __init__(self, sources: SourceRepository, styles: StyleRepository) -> None:
        """Wire the stores."""
        self._sources = sources
        self._styles = styles

    def execute(self) -> tuple[str, ClipStyle] | None:
        """`(source id, style)`, or `None` (a new video starts without a style)."""
        source = self._sources.current()
        if source is None:
            return None
        style = self._styles.current(source.id)
        return None if style is None else (source.id, style)


class SaveStyle:
    """Validate and store the style so a reload or restart keeps it."""

    def __init__(self, sources: SourceRepository, styles: StyleRepository) -> None:
        """Wire the stores."""
        self._sources = sources
        self._styles = styles

    def execute(self, source_id: str, style: ClipStyle) -> ClipStyle:
        """Store the style of the current video.

        Raises:
            StyleError: `NO_SOURCE` or `TEXT_TOO_LONG`.
        """
        source = _clippable_source(self._sources)
        if source.id != source_id:
            raise StyleError(StyleErrorCode.NO_SOURCE, "The video changed.")
        validate_style(style)
        self._styles.save(source_id, style)
        return style


class StartStylePreview:
    """Ask for a preview of the first clip with a style."""

    def __init__(
        self,
        sources: SourceRepository,
        settings: ClipSettingsRepository,
        previews: StylePreviewService,
        captions: CaptionRepository,
        moments: MomentRepository,
        app_settings: AppSettingsRepository,
    ) -> None:
        """Wire the stores and the preview renderer."""
        self._app_settings = app_settings
        self._sources = sources
        self._settings = settings
        self._previews = previews
        self._captions = captions
        self._moments = moments

    def execute(self, style: ClipStyle, part: PreviewPart, sample_text: str = "") -> PreviewState:
        """Check the request and queue it; the render itself runs on the preview thread.

        Raises:
            StyleError: `NO_SOURCE`, `NO_SETTINGS`, `TEXT_TOO_LONG` or `NOTHING_TO_PREVIEW`.
        """
        source = _clippable_source(self._sources)
        settings = self._settings.current()
        if settings is None or settings.source_id != source.id:
            raise StyleError(StyleErrorCode.NO_SETTINGS)
        validate_style(style)
        if not style.has_template(part):
            raise StyleError(StyleErrorCode.NOTHING_TO_PREVIEW, part.value)
        clips = clips_of(settings, whole_seconds(source.duration_seconds or 0))
        if not clips:
            raise StyleError(StyleErrorCode.NO_SETTINGS, "There are no clips.")
        words = usable_captions(self._captions.current(), source, clips)
        lines = words.lines_of(1) if words else ()
        if words and self._app_settings.hide_bad_words():
            lines = mask_lines(lines, words.unmasked_of(1))
        hook, opening = clip_extras(settings, style, self._moments.current(), video_key(source), 1)[
            0
        ]
        return self._previews.start(
            PreviewRequest(source, settings, style, part, clips, lines, sample_text, hook, opening)
        )
