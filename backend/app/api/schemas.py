"""Request and response shapes of the HTTP API."""

from __future__ import annotations

from pydantic import BaseModel

from app.application.job_use_cases import snapshot_event
from app.domain.clip_settings import ClipRange, ClipSettings, OutputMode, SplitMode
from app.domain.job import ClipJob, Job, ProgressEvent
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


class ClipJobResponse(BaseModel):
    """One clip of a job."""

    position: int
    start: int
    end: int
    status: str
    step: str | None
    progress: float
    output_path: str | None
    error: str | None

    @classmethod
    def from_domain(cls, clip: ClipJob) -> ClipJobResponse:
        """Convert the domain object into its API shape."""
        return cls(
            position=clip.position,
            start=clip.clip.start,
            end=clip.clip.end,
            status=clip.status.value,
            step=clip.step.value if clip.step else None,
            progress=clip.progress,
            output_path=clip.output_path,
            error=clip.error,
        )


class ProgressEventResponse(BaseModel):
    """One progress update (also the payload of the SSE stream)."""

    job_id: str
    status: str
    step: str | None
    clip_index: int | None
    clip_count: int
    percent: float
    step_percent: float | None

    @classmethod
    def from_domain(cls, event: ProgressEvent) -> ProgressEventResponse:
        """Convert the domain object into its API shape."""
        return cls(
            job_id=event.job_id,
            status=event.status.value,
            step=event.step.value if event.step else None,
            clip_index=event.clip_index,
            clip_count=event.clip_count,
            percent=event.percent,
            step_percent=event.step_percent,
        )


class JobResponse(BaseModel):
    """A job with its clips and its current progress."""

    id: str
    title: str
    status: str
    step: str | None
    error: str | None
    download_mode: str
    keep_downloads: bool
    output_dir: str
    progress: ProgressEventResponse
    clips: list[ClipJobResponse]

    @classmethod
    def from_domain(cls, job: Job, output_dir: str) -> JobResponse:
        """Convert the domain object into its API shape."""
        return cls(
            id=job.id,
            title=job.source.title,
            status=job.status.value,
            step=job.step.value if job.step else None,
            error=job.error,
            download_mode=job.download_mode.value,
            keep_downloads=job.keep_downloads,
            output_dir=output_dir,
            progress=ProgressEventResponse.from_domain(snapshot_event(job)),
            clips=[ClipJobResponse.from_domain(clip) for clip in job.clips],
        )


class CurrentJobResponse(BaseModel):
    """The latest job, or `null` when none was started yet."""

    job: JobResponse | None


class AppSettingsModel(BaseModel):
    """Settings of the whole app."""

    keep_downloads: bool
