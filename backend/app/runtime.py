"""Composition root of the processing engine: builds the real ports and wires them together."""

from __future__ import annotations

from dataclasses import dataclass

from app.application.clip_pipeline import AcquireMedia, ClipPipeline, FindSpeaker, RenderClip
from app.application.job_ports import DiskSpace, FolderOpener, JobFolders, ThumbnailMaker
from app.application.job_runner import JobRunner
from app.application.job_worker import JobWorker
from app.config import Settings
from app.infrastructure.disk import ShutilDiskSpace
from app.infrastructure.event_broker import EventBroker
from app.infrastructure.face_finder import MediaPipeSubjectFinder
from app.infrastructure.ffmpeg_render import FfmpegClipRenderer
from app.infrastructure.ffmpeg_thumbnail import FfmpegThumbnailMaker
from app.infrastructure.folder_opener import SystemFolderOpener
from app.infrastructure.job_repository import SqliteJobRepository
from app.infrastructure.media_probe import FfprobeMediaProbe
from app.infrastructure.ytdlp_download import YtDlpProcessDownloader


@dataclass(frozen=True, slots=True)
class Runtime:
    """What the API needs from the processing engine."""

    folders: JobFolders
    worker: JobWorker
    broker: EventBroker
    disk: DiskSpace
    thumbnails: ThumbnailMaker
    opener: FolderOpener


def build_runtime(settings: Settings) -> Runtime:
    """Create the worker with the real yt-dlp, FFmpeg and face finder.

    The clip steps are listed here in order. To add intros, outros or captions later, add their
    step to this list (before `RenderClip` to change the picture, after it to post-process).
    """
    folders = JobFolders(settings.temp_dir, settings.cache_dir, settings.output_dir)
    broker = EventBroker()
    downloader = YtDlpProcessDownloader()
    pipeline = ClipPipeline(
        [
            AcquireMedia(downloader, FfprobeMediaProbe()),
            FindSpeaker(MediaPipeSubjectFinder(settings.models_dir)),
            RenderClip(FfmpegClipRenderer(settings.temp_dir)),
        ]
    )
    runner = JobRunner(SqliteJobRepository(settings.db_path), downloader, pipeline, folders, broker)
    return Runtime(
        folders,
        JobWorker(runner),
        broker,
        ShutilDiskSpace(),
        FfmpegThumbnailMaker(settings.thumbnails_dir),
        SystemFolderOpener(),
    )
