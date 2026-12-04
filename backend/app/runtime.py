"""Composition root of the processing engine: builds the real ports and wires them together."""

from __future__ import annotations

from dataclasses import dataclass

from app.application.caption_service import CaptionService
from app.application.clip_pipeline import AcquireMedia, ClipPipeline, FindSpeaker, RenderClip
from app.application.folders import FolderDefaults, FolderService
from app.application.graphics import GraphicsService
from app.application.heavy_work import HeavySlot
from app.application.job_ports import DiskSpace, FolderOpener, JobFolders, ThumbnailMaker
from app.application.job_runner import JobRunner
from app.application.job_worker import JobWorker
from app.application.style_preview import StylePreviewService
from app.config import Settings
from app.infrastructure.caption_repository import SqliteCaptionRepository
from app.infrastructure.disk import ShutilDiskSpace
from app.infrastructure.event_broker import EventBroker
from app.infrastructure.face_finder import MediaPipeSubjectFinder
from app.infrastructure.ffmpeg_audio import FfmpegAudioExtractor
from app.infrastructure.ffmpeg_render import FfmpegClipRenderer
from app.infrastructure.ffmpeg_thumbnail import FfmpegThumbnailMaker
from app.infrastructure.folder_opener import SystemFolderOpener
from app.infrastructure.folder_system import LocalFolderSystem
from app.infrastructure.gpu_probe import NvidiaProbe
from app.infrastructure.job_repository import SqliteJobRepository
from app.infrastructure.media_probe import FfprobeMediaProbe
from app.infrastructure.storage_settings import SqliteStorageSettings
from app.infrastructure.whisper_model import WhisperModelStore
from app.infrastructure.whisper_transcriber import ProcessTranscriber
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
    previews: StylePreviewService
    captions: CaptionService
    # Shared by clip jobs, previews, captions, housekeeping and folder moves: one heavy thing at a
    # time, so two things never compete for the graphics card either.
    slot: HeavySlot
    storage: FolderService
    graphics: GraphicsService


def build_runtime(settings: Settings) -> Runtime:
    """Create the worker, the preview renderer and the caption job with the real tools.

    The clip steps are listed here in order.
    """
    # The starting point; the folder service puts the chosen folders in at startup.
    folders = JobFolders(settings.data_dir, settings.output_dir)
    chosen = SqliteStorageSettings(settings.db_path)
    graphics = GraphicsService(NvidiaProbe(), chosen)
    jobs = SqliteJobRepository(settings.db_path)
    disk = ShutilDiskSpace()
    broker = EventBroker()
    downloader = YtDlpProcessDownloader()
    probe = FfprobeMediaProbe()
    renderer = FfmpegClipRenderer(lambda: folders.temp, use_gpu=graphics.export_on_gpu)
    pipeline = ClipPipeline(
        [
            AcquireMedia(downloader, probe),
            FindSpeaker(MediaPipeSubjectFinder(lambda: folders.models)),
            RenderClip(renderer),
        ]
    )
    runner = JobRunner(jobs, downloader, pipeline, folders, broker)
    # Clip jobs, previews and captions share one slot: only one heavy job runs at a time.
    slot = HeavySlot()
    previews = StylePreviewService(downloader, probe, renderer, folders, slot)
    captions = CaptionService(
        SqliteCaptionRepository(settings.db_path),
        downloader,
        probe,
        FfmpegAudioExtractor(),
        WhisperModelStore(lambda: folders.models),
        ProcessTranscriber(graphics.speech_compute_type),
        folders,
        slot,
    )
    defaults = FolderDefaults(
        settings.data_dir,
        settings.output_dir,
        settings.preferred_work,
        settings.preferred_clips,
    )
    storage = FolderService(
        chosen, folders, defaults, LocalFolderSystem(), disk, jobs, captions, previews, slot
    )
    return Runtime(
        folders,
        JobWorker(runner, slot),
        broker,
        disk,
        FfmpegThumbnailMaker(lambda: folders.thumbnails),
        SystemFolderOpener(),
        previews,
        captions,
        slot,
        storage,
        graphics,
    )
