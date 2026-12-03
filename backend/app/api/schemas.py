"""Request and response shapes of the HTTP API."""

from __future__ import annotations

from pydantic import BaseModel

from app.domain.clip_settings import ClipRange, ClipSettings, OutputMode, SplitMode
from app.domain.source import Source
from app.domain.tools import ToolStatus


class ToolStatusResponse(BaseModel):
    """One external tool as shown to the frontend."""

    available: bool
    version: str | None
    path: str | None

    @classmethod
    def from_domain(cls, status: ToolStatus) -> ToolStatusResponse:
        """Convert the domain object into its API shape."""
        return cls(available=status.available, version=status.version, path=status.path)


class HealthResponse(BaseModel):
    """Answer of `/api/health`: the server is up, plus which tools it can use."""

    status: str
    tools: dict[str, ToolStatusResponse]


class LinkRequest(BaseModel):
    """Body of `POST /api/source/link`: whatever the person pasted."""

    url: str


class FileRequest(BaseModel):
    """Body of `POST /api/source/file`: the path of a video file on this PC."""

    path: str


class SourceResponse(BaseModel):
    """The chosen video as shown to the frontend. The local file path is not exposed."""

    id: str
    kind: str
    title: str
    channel: str | None
    duration_seconds: float | None
    thumbnail_url: str | None
    live_status: str
    is_clippable: bool
    url: str | None
    youtube_video_id: str | None
    extractor: str | None
    available_heights: list[int]
    width: int | None
    height: int | None
    is_vertical: bool

    @classmethod
    def from_domain(cls, source: Source) -> SourceResponse:
        """Convert the domain object into its API shape."""
        return cls(
            id=source.id,
            kind=source.kind.value,
            title=source.title,
            channel=source.channel,
            duration_seconds=source.duration_seconds,
            thumbnail_url=source.thumbnail_url,
            live_status=source.live_status.value,
            is_clippable=source.is_clippable,
            url=source.url,
            youtube_video_id=source.youtube_video_id,
            extractor=source.extractor,
            available_heights=list(source.available_heights),
            width=source.width,
            height=source.height,
            is_vertical=source.is_vertical,
        )


class CurrentSourceResponse(BaseModel):
    """The session's source, or `null` when none was chosen (or the file dialog was cancelled)."""

    source: SourceResponse | None


class UpdateYtDlpResponse(BaseModel):
    """Result of the yt-dlp update."""

    version: str


class ErrorBody(BaseModel):
    """Details of an error: a stable code plus the raw technical message."""

    code: str
    detail: str


class ErrorResponse(BaseModel):
    """Shape of every error answer of the source API."""

    error: ErrorBody


class ClipRangeModel(BaseModel):
    """One clip range in whole seconds."""

    start: int
    end: int


class ClipSettingsModel(BaseModel):
    """Clip settings as sent by and returned to the frontend."""

    source_id: str
    split_mode: SplitMode
    length_seconds: int
    clip_count: int
    start_from: int
    manual_clips: list[ClipRangeModel]
    output_mode: OutputMode
    crop_position: int

    def to_domain(self) -> ClipSettings:
        """Convert into the domain object (validation happens in the use case)."""
        return ClipSettings(
            source_id=self.source_id,
            split_mode=self.split_mode,
            length_seconds=self.length_seconds,
            clip_count=self.clip_count,
            start_from=self.start_from,
            manual_clips=tuple(ClipRange(clip.start, clip.end) for clip in self.manual_clips),
            output_mode=self.output_mode,
            crop_position=self.crop_position,
        )

    @classmethod
    def from_domain(cls, settings: ClipSettings) -> ClipSettingsModel:
        """Convert the domain object into its API shape."""
        return cls(
            source_id=settings.source_id,
            split_mode=settings.split_mode,
            length_seconds=settings.length_seconds,
            clip_count=settings.clip_count,
            start_from=settings.start_from,
            manual_clips=[ClipRangeModel(start=c.start, end=c.end) for c in settings.manual_clips],
            output_mode=settings.output_mode,
            crop_position=settings.crop_position,
        )


class CurrentClipSettingsResponse(BaseModel):
    """The saved settings of the current video, or `null` (the frontend then uses defaults)."""

    settings: ClipSettingsModel | None
