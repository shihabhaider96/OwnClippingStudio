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
from app.application.moment_listening import Listening
from app.application.moment_service import MomentService, SearchTools
from app.application.style_preview import StylePreviewService
from app.application.thumbnail_service import ThumbnailService
from app.config import Settings
from app.infrastructure.ass_subtitles import LibassMetrics
from app.infrastructure.caption_repository import SqliteCaptionRepository
from app.infrastructure.disk import ShutilDiskSpace
from app.infrastructure.event_broker import EventBroker
from app.infrastructure.face_finder import MediaPipeSubjectFinder, ensure_model
from app.infrastructure.ffmpeg_audio import FfmpegAudioExtractor
from app.infrastructure.ffmpeg_render import FfmpegClipRenderer
from app.infrastructure.ffmpeg_thumbnail import FfmpegThumbnailMaker
from app.infrastructure.folder_opener import SystemFolderOpener
from app.infrastructure.folder_system import LocalFolderSystem
from app.infrastructure.font_metrics import BundledFontMetrics
from app.infrastructure.gpu_probe import NvidiaProbe
from app.infrastructure.job_repository import (
    SqliteAppSettingsRepository,
    SqliteJobRepository,
)
from app.infrastructure.llama_server import LlamaLanguageModel
from app.infrastructure.media_probe import FfprobeMediaProbe
from app.infrastructure.moment_models import MomentModelStore
from app.infrastructure.moment_repository import (
    SqliteMomentRepository,
    SqliteRateRepository,
    SqliteResultRepository,
    SqliteTranscriptRepository,
)
from app.infrastructure.recordings import WavRecordings
from app.infrastructure.storage_settings import SqliteStorageSettings
from app.infrastructure.thumbnail_frames import FfmpegFrameAnalyzer
from app.infrastructure.thumbnail_render import FfmpegThumbnailRenderer
from app.infrastructure.thumbnail_repository import SqliteThumbnailRepository
from app.infrastructure.whisper_model import WhisperModelStore
from app.infrastructure.whisper_transcriber import ProcessTranscriber
from app.infrastructure.ytdlp_download import YtDlpProcessDownloader
from app.infrastructure.ytdlp_reader import YtDlpMetadataReader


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
    moments: MomentService
    # Shorts thumbnails of the finished clips (`thumbnails` above are the small card pictures).
    shorts: ThumbnailService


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
    # Clip jobs, previews and captions share one slot: only one heavy job runs at a time.
    slot = HeavySlot()
    shorts = ThumbnailService(
        SqliteThumbnailRepository(settings.db_path),
        FfmpegFrameAnalyzer(lambda: folders.models, ensure_model),
        FfmpegThumbnailRenderer(),
        LibassMetrics(BundledFontMetrics()),
        jobs,
        SqliteAppSettingsRepository(settings.db_path),
        probe,
        folders,
        slot,
    )
    runner = JobRunner(jobs, downloader, pipeline, folders, broker, shorts.make)
    previews = StylePreviewService(downloader, probe, renderer, folders, slot)
    speech_models = WhisperModelStore(lambda: folders.models)
    transcriber = ProcessTranscriber(graphics.speech_compute_type)
    captions = CaptionService(
        SqliteCaptionRepository(settings.db_path),
        downloader,
        probe,
        FfmpegAudioExtractor(),
        speech_models,
        transcriber,
        folders,
        slot,
    )
    transcripts = SqliteTranscriptRepository(settings.db_path)
    listening = Listening(
        transcripts,
        downloader,
        probe,
        FfmpegAudioExtractor(),
        WavRecordings(),
        transcriber,
        folders,
    )
    moments = MomentService(
        SearchTools(
            repository=SqliteMomentRepository(settings.db_path),
            transcripts=transcripts,
            speech_models=speech_models,
            models=MomentModelStore(lambda: folders.models),
            listening=listening,
            language_model=LlamaLanguageModel(lambda: folders.temp, graphics.language_model_on_gpu),
            replays=YtDlpMetadataReader(),
            rates=SqliteRateRepository(settings.db_path),
            results=SqliteResultRepository(settings.db_path),
            on_card=graphics.language_model_on_gpu,
        ),
        slot,
    )
    defaults = FolderDefaults(
        settings.data_dir,
        settings.output_dir,
        settings.preferred_work,
        settings.preferred_clips,
    )
    storage = FolderService(
        chosen,
        folders,
        defaults,
        LocalFolderSystem(),
        disk,
        jobs,
        captions,
        previews,
        slot,
        also_busy=lambda: moments.is_searching or shorts.is_busy,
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
        moments,
        shorts,
    )
