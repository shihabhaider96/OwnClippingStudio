"""Use cases of the Clip Settings step."""

from __future__ import annotations

from dataclasses import replace

from app.application.moment_ports import MomentRepository
from app.application.moment_use_cases import picked_moments
from app.application.preview_ports import (
    ClipSettingsRepository,
    FrameGrabber,
    StreamLocation,
    StreamResolver,
)
from app.application.source_ports import SourceRepository
from app.domain.captions import video_key
from app.domain.clip_settings import (
    ClipRange,
    ClipSettings,
    OutputMode,
    SettingsError,
    SettingsErrorCode,
    SplitMode,
    validate_settings,
    whole_seconds,
)
from app.domain.framing import PREVIEW_HEIGHT, PREVIEW_WIDTH, framing_filter
from app.domain.source import Source, SourceError, SourceErrorCode, SourceKind


class PreviewError(Exception):
    """The preview picture could not be made; `detail` keeps ffmpeg's message."""

    def __init__(self, detail: str) -> None:
        """Store the technical detail."""
        super().__init__(detail)
        self.detail = detail


def _clippable_source(repository: SourceRepository) -> Source:
    """The current source, which must exist and be ready for clipping."""
    source = repository.current()
    if source is None or not source.is_clippable or not source.duration_seconds:
        raise SettingsError(SettingsErrorCode.NO_SOURCE)
    return source


class GetClipSettings:
    """Return the saved settings, but only when they belong to the current source."""

    def __init__(self, sources: SourceRepository, settings: ClipSettingsRepository) -> None:
        """Wire the stores."""
        self._sources = sources
        self._settings = settings

    def execute(self) -> ClipSettings | None:
        """Settings of the current source, or `None` (a new video starts with defaults)."""
        source = self._sources.current()
        saved = self._settings.current()
        return saved if source and saved and saved.source_id == source.id else None


class SaveClipSettings:
    """Validate and store the settings so a reload keeps them."""

    def __init__(
        self,
        sources: SourceRepository,
        settings: ClipSettingsRepository,
        moments: MomentRepository,
    ) -> None:
        """Wire the stores."""
        self._sources = sources
        self._settings = settings
        self._moments = moments

    def execute(self, settings: ClipSettings) -> ClipSettings:
        """Store `settings` after checking them against the current video.

        Raises:
            SettingsError: when there is no usable source or the settings are not valid.
        """
        source = _clippable_source(self._sources)
        if settings.source_id != source.id:
            raise SettingsError(SettingsErrorCode.NO_SOURCE, "The video changed.")
        total = whole_seconds(source.duration_seconds or 0)
        if settings.split_mode is SplitMode.MOMENTS:
            # The moment list is the truth for what was picked; the browser only says "use it".
            picked = picked_moments(self._moments.current(), video_key(source))
            settings = replace(
                settings,
                moment_clips=tuple(ClipRange(m.start_ms / 1000, m.end_ms / 1000) for m in picked),
                moment_ids=tuple(m.id for m in picked),
            )
        validate_settings(settings, total, source.is_vertical)
        self._settings.save(settings)
        return settings


class GrabPreviewFrame:
    """One still picture of the first clip, framed in the chosen output format."""

    def __init__(
        self,
        sources: SourceRepository,
        resolver: StreamResolver,
        grabber: FrameGrabber,
    ) -> None:
        """Wire the source store, the stream finder and ffmpeg."""
        self._sources = sources
        self._resolver = resolver
        self._grabber = grabber

    def execute(self, seconds: float, mode: OutputMode, crop_position: int) -> bytes:
        """Grab ONE frame at `seconds` (the video is not downloaded) and frame it.

        Raises:
            SettingsError: when there is no usable source.
            SourceError: when the link's stream cannot be found.
            PreviewError: when ffmpeg fails.
        """
        source = _clippable_source(self._sources)
        location = self._locate(source)
        last = max(0.0, (source.duration_seconds or 0) - 1)
        video_filter = framing_filter(mode, crop_position, PREVIEW_WIDTH, PREVIEW_HEIGHT)
        return self._grabber.grab(location, min(max(0.0, seconds), last), video_filter)

    def _locate(self, source: Source) -> StreamLocation:
        """A file is read in place; a link is turned into a direct stream URL."""
        if source.kind is SourceKind.FILE and source.file_path:
            return StreamLocation(source.file_path)
        if source.url:
            return self._resolver.resolve(source.url)
        raise SourceError(SourceErrorCode.UNAVAILABLE, "The source has no location.")
