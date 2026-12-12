"""Request and response shapes of the HTTP API."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from app.application.caption_use_cases import CaptionsView
from app.application.folders import FoldersView, FolderView, MoveState
from app.application.graphics import GraphicsStatus
from app.application.job_use_cases import snapshot_event
from app.application.result_use_cases import file_size
from app.application.style_preview import PreviewState
from app.domain.bad_words import masked_words
from app.domain.caption_settings import (
    CaptionHighlight,
    CaptionLanguage,
    CaptionPosition,
    CaptionQuality,
    CaptionSettings,
    CaptionSize,
    CaptionSource,
    CaptionTemplate,
)
from app.domain.clip_settings import ClipRange, ClipSettings, OutputMode, SplitMode
from app.domain.clip_style import ClipStyle, PreviewPart
from app.domain.graphics import GpuPart
from app.domain.job import ClipJob, ClipStatus, Job, ProgressEvent
from app.domain.source import Source, SourceKind
from app.domain.style_timeline import finished_length_ms
from app.domain.template_catalog import IntroTemplate, OutroTemplate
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
    """The chosen video as shown to the frontend.

    The app is local-only, so the path of a chosen local file is shown to its owner (tooltip).
    """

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
    # Only for local files: name with extension, size, the folder and the full path.
    file_name: str | None = None
    file_size_bytes: int | None = None
    folder: str | None = None
    file_path: str | None = None

    @classmethod
    def from_domain(cls, source: Source) -> SourceResponse:
        """Convert the domain object into its API shape.

        A local file gets its own thumbnail address (`?v=` makes the browser load a new picture
        when another file is chosen) and its file details, read from the disk now.
        """
        file_name: str | None = None
        file_size_bytes: int | None = None
        folder: str | None = None
        file_path: str | None = None
        thumbnail = source.thumbnail_url
        if source.kind is SourceKind.FILE and source.file_path:
            path = Path(source.file_path)
            file_name, folder, file_path = path.name, str(path.parent), str(path)
            file_size_bytes = file_size(source.file_path)
            thumbnail = f"/api/source/file/thumbnail?v={source.id}"
        return cls(
            file_name=file_name,
            file_size_bytes=file_size_bytes,
            folder=folder,
            file_path=file_path,
            id=source.id,
            kind=source.kind.value,
            title=source.title,
            channel=source.channel,
            duration_seconds=source.duration_seconds,
            thumbnail_url=thumbnail,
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
    """One clip range in seconds: whole for auto and manual clips, finer for moments."""

    start: int | float
    end: int | float


class ClipSettingsModel(BaseModel):
    """Clip settings as sent by and returned to the frontend."""

    source_id: str
    split_mode: SplitMode
    length_seconds: int
    clip_count: int
    start_from: int
    manual_clips: list[ClipRangeModel]
    # Read only: filled in from the picked moments when the settings are saved.
    moment_clips: list[ClipRangeModel] = []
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
            moment_clips=[ClipRangeModel(start=c.start, end=c.end) for c in settings.moment_clips],
            output_mode=settings.output_mode,
            crop_position=settings.crop_position,
        )


class CurrentClipSettingsResponse(BaseModel):
    """The saved settings of the current video, or `null` (the frontend then uses defaults)."""

    settings: ClipSettingsModel | None


class CaptionSettingsModel(BaseModel):
    """The caption choices as sent by and returned to the frontend."""

    template: CaptionTemplate = CaptionTemplate.NONE
    position: CaptionPosition = CaptionPosition.BOTTOM
    size: CaptionSize = CaptionSize.MEDIUM
    highlight: CaptionHighlight = CaptionHighlight.YELLOW
    source: CaptionSource = CaptionSource.AUTO
    language: CaptionLanguage = CaptionLanguage.AUTO
    save_subtitle_file: bool = False
    quality: CaptionQuality = CaptionQuality.FAST

    def to_domain(self) -> CaptionSettings:
        """Convert into the domain object."""
        return CaptionSettings(
            template=self.template,
            position=self.position,
            size=self.size,
            highlight=self.highlight,
            source=self.source,
            language=self.language,
            save_subtitle_file=self.save_subtitle_file,
            quality=self.quality,
        )

    @classmethod
    def from_domain(cls, settings: CaptionSettings) -> CaptionSettingsModel:
        """Convert the domain object into its API shape."""
        return cls(
            template=settings.template,
            position=settings.position,
            size=settings.size,
            highlight=settings.highlight,
            source=settings.source,
            language=settings.language,
            save_subtitle_file=settings.save_subtitle_file,
            quality=settings.quality,
        )


class StyleModel(BaseModel):
    """The style as sent by and returned to the frontend; blank text means the default."""

    source_id: str
    intro: IntroTemplate
    outro: OutroTemplate
    intro_text: str
    outro_text: str
    captions: CaptionSettingsModel = Field(default_factory=CaptionSettingsModel)
    ai_hook: bool = True
    cold_open: bool = False

    def to_domain(self) -> ClipStyle:
        """Convert into the domain object (validation happens in the use case)."""
        return ClipStyle(
            self.intro,
            self.outro,
            self.intro_text,
            self.outro_text,
            self.captions.to_domain(),
            self.ai_hook,
            self.cold_open,
        )

    @classmethod
    def from_domain(cls, source_id: str, style: ClipStyle) -> StyleModel:
        """Convert the domain object into its API shape."""
        return cls(
            source_id=source_id,
            intro=style.intro,
            outro=style.outro,
            intro_text=style.intro_text,
            outro_text=style.outro_text,
            captions=CaptionSettingsModel.from_domain(style.captions),
            ai_hook=style.ai_hook,
            cold_open=style.cold_open,
        )


class CurrentStyleResponse(BaseModel):
    """The saved style of the current video, or `null` (no style)."""

    style: StyleModel | None


class PreviewBody(BaseModel):
    """Body of `POST /api/style/preview`."""

    part: PreviewPart
    style: StyleModel
    # Shown as captions while the clip has none yet; the words come from the interface texts.
    sample_text: str = Field(default="", max_length=80)


class PreviewResponse(BaseModel):
    """The state of a preview (also the payload of its event stream)."""

    id: str
    status: str
    error: str | None

    @classmethod
    def from_domain(cls, state: PreviewState) -> PreviewResponse:
        """Convert the application object into its API shape."""
        return cls(id=state.id, status=state.status.value, error=state.error)


class ClipJobResponse(BaseModel):
    """One clip of a job."""

    position: int
    start: int | float
    end: int | float
    status: str
    step: str | None
    progress: float
    output_path: str | None
    error: str | None
    # Size of the finished file; `null` when there is none (not made, deleted or removed by hand).
    size_bytes: int | None = None
    # True when a finished clip's file is no longer on the disk.
    file_missing: bool = False
    # How long the finished clip plays: the cold open and the cards of the style are included.
    length_seconds: float = 0.0

    @classmethod
    def from_domain(cls, clip: ClipJob, style: ClipStyle) -> ClipJobResponse:
        """Convert the domain object into its API shape."""
        size = file_size(clip.output_path) if clip.status is ClipStatus.DONE else None
        opening = clip.cold_open.length if clip.cold_open else 0.0
        return cls(
            size_bytes=size,
            length_seconds=finished_length_ms(style, float(clip.clip.length), opening) / 1000,
            file_missing=clip.status is ClipStatus.DONE and size is None,
            position=clip.position,
            start=clip.clip.start,
            end=clip.clip.end,
            status=clip.status.value,
            step=clip.step.value if clip.step else None,
            progress=clip.progress,
            output_path=clip.output_path,
            error=clip.error,
        )


class JobHistoryResponse(BaseModel):
    """The newest jobs first."""

    jobs: list[JobResponse]


class TemporaryFilesResponse(BaseModel):
    """Space taken by temporary files and by the downloads kept on purpose."""

    temporary_bytes: int
    kept_bytes: int


class ClearFilesBody(BaseModel):
    """What to delete: temporary files, and optionally the kept downloads."""

    include_kept: bool = False


class ClearFilesResponse(TemporaryFilesResponse):
    """What was freed, and what is left."""

    freed_bytes: int


class StartJobBody(BaseModel):
    """Body of `POST /api/jobs`: the video the person is looking at."""

    source_id: str | None = None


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
    # ISO time in UTC.
    created_at: str
    progress: ProgressEventResponse
    clips: list[ClipJobResponse]

    @classmethod
    def from_domain(cls, job: Job, output_dir: str) -> JobResponse:
        """Convert the domain object into its API shape.

        `output_dir` is where new clips go; a job whose clips were written elsewhere (the folder
        was changed since) reports that folder instead.
        """
        written = next((clip.output_path for clip in job.clips if clip.output_path), None)
        if written:
            output_dir = str(Path(written).parent)
        return cls(
            id=job.id,
            title=job.source.title,
            status=job.status.value,
            step=job.step.value if job.step else None,
            error=job.error,
            download_mode=job.download_mode.value,
            keep_downloads=job.keep_downloads,
            output_dir=output_dir,
            created_at=job.created_at,
            progress=ProgressEventResponse.from_domain(snapshot_event(job)),
            clips=[ClipJobResponse.from_domain(clip, job.style) for clip in job.clips],
        )


class CurrentJobResponse(BaseModel):
    """The latest job, or `null` when none was started yet."""

    job: JobResponse | None


class AppSettingsModel(BaseModel):
    """Settings of the whole app."""

    keep_downloads: bool
    # The language Find moments and captions start with.
    my_language: CaptionLanguage
    hide_bad_words: bool


class AppSettingsChange(BaseModel):
    """What `PUT /api/app-settings` changes; settings that are left out stay as they are."""

    keep_downloads: bool | None = None
    my_language: CaptionLanguage | None = None
    hide_bad_words: bool | None = None


class StorageResponse(BaseModel):
    """The numbers of the "Storage" note on the Results screen."""

    free_bytes: int
    today_bytes: int
    today_clips: int
    output_dir: str


class FolderResponse(BaseModel):
    """One folder: where it is, the room left, and why it is not the wanted one."""

    path: str
    free_bytes: int
    note: str | None
    wanted: str | None

    @classmethod
    def from_domain(cls, folder: FolderView) -> FolderResponse:
        """Convert the view into its API shape."""
        return cls(
            path=str(folder.path),
            free_bytes=folder.free_bytes,
            note=folder.note.value if folder.note else None,
            wanted=str(folder.wanted) if folder.wanted else None,
        )


class MoveResponse(BaseModel):
    """How far moving the work folder is; `error` is a stable code."""

    status: str
    percent: float
    target: str | None
    error: str | None

    @classmethod
    def from_domain(cls, move: MoveState) -> MoveResponse:
        """Convert the state into its API shape."""
        return cls(
            status=move.status.value, percent=move.percent, target=move.target, error=move.error
        )


class FoldersResponse(BaseModel):
    """Both folders of the app and the move."""

    clips: FolderResponse
    work: FolderResponse
    move: MoveResponse

    @classmethod
    def from_domain(cls, view: FoldersView) -> FoldersResponse:
        """Convert the view into its API shape."""
        return cls(
            clips=FolderResponse.from_domain(view.clips),
            work=FolderResponse.from_domain(view.work),
            move=MoveResponse.from_domain(view.move),
        )


class FolderBody(BaseModel):
    """A folder the person chose."""

    path: str = Field(min_length=1, max_length=1000)


class PickedFolderResponse(BaseModel):
    """The folder chosen in the dialog, or `null` when it was closed."""

    path: str | None


class GpuResponse(BaseModel):
    """The graphics card as it is right now."""

    name: str
    driver: str
    total_bytes: int
    free_bytes: int


class GpuPartResponse(BaseModel):
    """Whether a part of the app can use the card, and why not."""

    available: bool
    reason: str | None

    @classmethod
    def from_domain(cls, part: GpuPart) -> GpuPartResponse:
        """Convert the part into its API shape."""
        return cls(available=part.available, reason=part.reason.value if part.reason else None)


class GraphicsResponse(BaseModel):
    """The "Use graphics card" switch and what it applies to."""

    enabled: bool
    gpu: GpuResponse | None
    export: GpuPartResponse
    captions: GpuPartResponse

    @classmethod
    def from_domain(cls, status: GraphicsStatus) -> GraphicsResponse:
        """Convert the status into its API shape."""
        gpu = status.gpu
        return cls(
            enabled=status.enabled,
            gpu=GpuResponse(
                name=gpu.name,
                driver=gpu.driver,
                total_bytes=gpu.total_bytes,
                free_bytes=gpu.free_bytes,
            )
            if gpu
            else None,
            export=GpuPartResponse.from_domain(status.export),
            captions=GpuPartResponse.from_domain(status.captions),
        )


class GraphicsBody(BaseModel):
    """Turn the use of the graphics card on or off."""

    enabled: bool


class CaptionLineModel(BaseModel):
    """One caption line; times are milliseconds from the start of its clip."""

    start_ms: int
    end_ms: int
    text: str


class MaskedWordModel(BaseModel):
    """An offensive word of a clip: how it is drawn masked, and whether it is shown on purpose."""

    word: str
    shown: str
    # True when the finished clip shows the word itself (the person chose it, or masking is off).
    uncensored: bool


class ClipCaptionsModel(BaseModel):
    """One current clip and its caption lines."""

    clip_number: int
    length_ms: int
    lines: list[CaptionLineModel]
    masked_words: list[MaskedWordModel]


class UncensorBody(BaseModel):
    """Show (`show`) or mask again one offensive word of one clip."""

    word: str = Field(max_length=60)
    show: bool


class CaptionProgressModel(BaseModel):
    """How far the running caption job is."""

    stage: str
    clip_number: int
    clip_count: int
    percent: float


class CaptionsResponse(BaseModel):
    """The captions of the current video (also the payload of their event stream)."""

    status: str
    error: str | None
    progress: CaptionProgressModel | None
    revision: int
    exists: bool
    outdated: bool
    # The speech models already downloaded to this PC.
    ready_models: list[CaptionQuality]
    # The model of the stored captions (the one being downloaded or used while writing).
    quality: CaptionQuality
    clips: list[ClipCaptionsModel]
    # Offensive words are masked in the finished clips.
    hide_bad_words: bool

    @classmethod
    def from_domain(cls, view: CaptionsView) -> CaptionsResponse:
        """Convert the application object into its API shape."""
        progress = view.progress
        return cls(
            status=view.status.value,
            error=view.error,
            progress=None
            if progress is None
            else CaptionProgressModel(
                stage=progress.stage.value,
                clip_number=progress.clip_number,
                clip_count=progress.clip_count,
                percent=progress.percent,
            ),
            revision=view.revision,
            exists=view.exists,
            outdated=view.outdated,
            ready_models=list(view.ready_models),
            quality=view.quality,
            clips=[
                ClipCaptionsModel(
                    clip_number=clip.clip_number,
                    length_ms=clip.length_ms,
                    lines=[
                        CaptionLineModel(start_ms=line.start_ms, end_ms=line.end_ms, text=line.text)
                        for line in clip.lines
                    ],
                    masked_words=[
                        MaskedWordModel(
                            word=found.word,
                            shown=found.shown,
                            uncensored=not view.hide_bad_words or found.word in clip.unmasked,
                        )
                        for found in masked_words(clip.lines)
                    ],
                )
                for clip in view.clips
            ],
            hide_bad_words=view.hide_bad_words,
        )


class CaptionEditBody(BaseModel):
    """One change of the caption editor: `index` is `null` for a new line, blank text deletes."""

    index: int | None
    text: str = Field(max_length=200)
    start_ms: int
