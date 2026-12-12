"""Fake ports for the processing-engine tests: no yt-dlp, FFmpeg or face finder is run."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from app.application.caption_service import CaptionService
from app.application.clip_pipeline import AcquireMedia, ClipPipeline, FindSpeaker, RenderClip
from app.application.folders import FolderDefaults, FolderService
from app.application.graphics import GraphicsService
from app.application.heavy_work import HeavySlot
from app.application.job_ports import (
    Cancelled,
    CancelToken,
    JobFolders,
    ProgressCallback,
    RenderRequest,
    StepFailedError,
)
from app.application.job_runner import JobRunner
from app.application.job_worker import JobWorker
from app.application.source_ports import MediaFileInfo
from app.application.style_preview import StylePreviewService
from app.application.thumbnail_ports import FrameSource
from app.application.thumbnail_service import ThumbnailService
from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.captions import CaptionWord
from app.domain.clip_settings import ClipRange, ClipSettings, OutputMode
from app.domain.crop_path import SubjectSample
from app.domain.download_plan import DownloadMode
from app.domain.graphics import GpuInfo, GpuPart, GpuReason
from app.domain.job import ClipJob, Job, ProgressEvent
from app.domain.source import Source, SourceKind
from app.domain.style_layout import Font
from app.domain.thumbnail import FrameStats, Region, TextLayout
from app.infrastructure.caption_repository import SqliteCaptionRepository
from app.infrastructure.event_broker import EventBroker
from app.infrastructure.folder_system import LocalFolderSystem
from app.infrastructure.job_repository import (
    SqliteAppSettingsRepository,
    SqliteJobRepository,
)
from app.infrastructure.storage_settings import SqliteStorageSettings
from app.infrastructure.thumbnail_repository import SqliteThumbnailRepository
from app.runtime import Runtime


class FakeDownloader:
    """Writes small files instead of downloading."""

    def __init__(self) -> None:
        """Remember what was asked for; tests set the failures."""
        self.sections: list[tuple[str, tuple[int, int]]] = []
        self.full: list[str] = []
        self.error: StepFailedError | None = None
        self.fail_section_starting: int | None = None
        self.ticks = 1
        self.audio: list[tuple[str, tuple[int, int]]] = []
        # Links whose whole sound was fetched.
        self.sound: list[str] = []

    def download_audio_section(
        self,
        url: str,
        section: tuple[int, int],
        target_stem: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> Path:
        """Pretend to fetch the sound of a section."""
        cancel.raise_if_cancelled()
        if self.error:
            raise self.error
        self.audio.append((url, section))
        on_progress(1.0)
        path = target_stem.with_suffix(".m4a")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"sound")
        return path

    def download_audio(
        self, url: str, target_stem: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> Path:
        """Pretend to fetch the sound of the whole video."""
        cancel.raise_if_cancelled()
        if self.error:
            raise self.error
        self.sound.append(url)
        on_progress(1.0)
        path = target_stem.with_suffix(".m4a")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"sound")
        return path

    def download_section(
        self,
        url: str,
        section: tuple[int, int],
        target_stem: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> Path:
        """Pretend to fetch a section, or fail as the test asked."""
        cancel.raise_if_cancelled()
        if self.error or self.fail_section_starting == section[0]:
            raise self.error or StepFailedError("unavailable", "gone")
        self.sections.append((url, section))
        for step in range(self.ticks):
            on_progress((step + 1) / self.ticks)
        path = target_stem.with_suffix(".mp4")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"section")
        return path

    def download_full(
        self, url: str, target_stem: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> Path:
        """Pretend to fetch the whole video."""
        cancel.raise_if_cancelled()
        if self.error:
            raise self.error
        self.full.append(url)
        on_progress(0.5)
        path = target_stem.with_suffix(".mp4")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"full")
        return path


class FakeProbe:
    """Always reports a 1920x1080 video."""

    def __init__(self) -> None:
        """A normal video that a test can reshape."""
        self.size = (1920, 1080)
        self.has_audio = True
        # Long enough for any clip; a test shortens it to look like a cut-off download.
        self.duration = 36_000.0
        self.has_video = True

    def probe(self, path: str) -> MediaFileInfo:
        """Describe whatever the test configured."""
        return MediaFileInfo(
            self.duration, self.has_video, self.size[0], self.size[1], has_audio=self.has_audio
        )


class FakeFinder:
    """Returns canned speaker samples."""

    def __init__(self, centers: list[float | None] | None = None) -> None:
        """Take the speaker positions to report."""
        self.centers: list[float | None] = centers or [0.3, 0.3, 0.3]
        self.calls: list[tuple[Path, float, float, tuple[int, int]]] = []

    def find(
        self,
        media: Path,
        start_offset: float,
        length: float,
        size: tuple[int, int],
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> list[SubjectSample]:
        """Report the canned positions, one every 400 ms."""
        self.calls.append((media, start_offset, length, size))
        return [SubjectSample(i * 400, c) for i, c in enumerate(self.centers)]


class FakeRenderer:
    """Writes the output file; can fail or be cancelled on chosen clips."""

    def __init__(self) -> None:
        """Keep every request so tests can inspect it."""
        self.requests: list[RenderRequest] = []
        # Raised by every render, for failures no step foresees.
        self.error: Exception | None = None
        self.fail_on: set[int] = set()
        self.cancel_on: int | None = None
        # This render hangs (like a long FFmpeg run) until it is stopped; `blocked` says it began.
        self.block_on: int | None = None
        self.blocked = threading.Event()
        self.ticks = 1

    def render(
        self, request: RenderRequest, on_progress: ProgressCallback, cancel: CancelToken
    ) -> None:
        """Write a stand-in clip, or raise the configured error."""
        if self.error:
            raise self.error
        number = len(self.requests) + 1
        self.requests.append(request)
        request.output_path.write_bytes(b"half")
        for step in range(self.ticks):
            on_progress((step + 1) / self.ticks)
        if self.block_on == number:
            stopped = threading.Event()
            forget = cancel.on_cancel(stopped.set)
            self.blocked.set()
            assert stopped.wait(10)
            forget()
            raise Cancelled
        if self.cancel_on == number:
            cancel.cancel()
            raise Cancelled
        if number in self.fail_on:
            raise StepFailedError("ffmpeg_failed", "boom")
        request.output_path.write_bytes(b"clip")


class FakeAudio:
    """Remembers which sound was cut."""

    def __init__(self) -> None:
        """Remember which pieces were cut."""
        self.calls: list[tuple[Path, float, float]] = []

    def extract(
        self, media: Path, start: float, length: float, target: Path, cancel: CancelToken
    ) -> None:
        """Write a stand-in sound file."""
        self.calls.append((media, start, length))
        target.write_bytes(b"wave")


class FakeModel:
    """Speech models that are "downloaded" at their first use."""

    def __init__(self) -> None:
        """Nothing is downloaded yet."""
        self.ready: set[CaptionQuality] = set()
        self.error: StepFailedError | None = None

    def is_ready(self, quality: CaptionQuality) -> bool:
        """Whether this model counts as downloaded."""
        return quality in self.ready

    def missing_bytes(self, quality: CaptionQuality) -> int:
        """A stand-in size until the model counts as downloaded."""
        return 0 if quality in self.ready else 100

    def ensure(
        self, quality: CaptionQuality, on_progress: ProgressCallback, cancel: CancelToken
    ) -> Path:
        """Pretend to download the model, or fail as the test asked."""
        if self.error:
            raise self.error
        on_progress(1.0)
        self.ready.add(quality)
        return Path(f"model-{quality.value}")


class FakeTranscriber:
    """Says "hello world" in every clip; can hang or fail on a chosen call."""

    def __init__(self) -> None:
        """Nothing was opened or heard yet."""
        self.languages: list[CaptionLanguage] = []
        # One entry per session, so tests can see that a job loads its model once.
        self.opened: list[Path] = []
        self.closed = 0
        self.words = [CaptionWord(" hello", 1000, 1400), CaptionWord(" world", 1400, 2000)]
        self.fail_on: int | None = None
        self.block_on: int | None = None
        self.blocked = threading.Event()

    @contextmanager
    def open(self, model: Path, language: CaptionLanguage) -> Iterator[FakeSpeech]:
        """Count how often a model is loaded and released."""
        self.opened.append(model)
        try:
            yield FakeSpeech(self, language)
        finally:
            self.closed += 1

    def hear(
        self, language: CaptionLanguage, on_progress: ProgressCallback, cancel: CancelToken
    ) -> list[CaptionWord]:
        """One transcription inside a session."""
        self.languages.append(language)
        number = len(self.languages)
        on_progress(0.5)
        if self.block_on == number:
            stopped = threading.Event()
            forget = cancel.on_cancel(stopped.set)
            self.blocked.set()
            assert stopped.wait(10)
            forget()
            raise Cancelled
        if self.fail_on == number:
            raise StepFailedError("transcription_failed", "boom")
        return list(self.words)


class FakeSpeech:
    """A session of the fake transcriber."""

    def __init__(self, owner: FakeTranscriber, language: CaptionLanguage) -> None:
        """Remember whose session this is."""
        self._owner = owner
        self._language = language

    def transcribe(
        self, audio: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> list[CaptionWord]:
        """Hand the request to the transcriber that opened this session."""
        return self._owner.hear(self._language, on_progress, cancel)


@dataclass
class FakeDisk:
    """Free space the test chooses."""

    free: int = 10**15
    same: bool = True

    def free_bytes(self, folder: Path) -> int:
        """The free space the test chose."""
        return self.free

    def same_drive(self, first: Path, second: Path) -> bool:
        """The drive layout the test chose."""
        return self.same


@dataclass
class Collector:
    """Remembers every event it was given."""

    events: list[ProgressEvent] = field(default_factory=list)

    def publish(self, event: ProgressEvent) -> None:
        """Keep the event."""
        self.events.append(event)


@dataclass
class Engine:
    """Everything a runner test needs."""

    downloader: FakeDownloader
    probe: FakeProbe
    finder: FakeFinder
    renderer: FakeRenderer
    folders: JobFolders
    runner: JobRunner
    events: Collector


def make_engine(tmp_path: Path, db_path: Path) -> Engine:
    """A runner wired to fakes and a real SQLite file."""
    folders = JobFolders(tmp_path, tmp_path / "out")
    downloader, probe, finder, renderer = (
        FakeDownloader(),
        FakeProbe(),
        FakeFinder(),
        FakeRenderer(),
    )
    events = Collector()
    pipeline = ClipPipeline(
        [AcquireMedia(downloader, probe), FindSpeaker(finder), RenderClip(renderer)]
    )
    runner = JobRunner(SqliteJobRepository(db_path), downloader, pipeline, folders, events)
    return Engine(downloader, probe, finder, renderer, folders, runner, events)


class FakeAnalyzer:
    """Pretends to look through a clip: a sharp, smiling face in every frame."""

    def __init__(self) -> None:
        """Remember what was asked for; tests set the failure."""
        self.sources: list[FrameSource] = []
        self.error: StepFailedError | None = None

    def sample(self, source: FrameSource, cancel: CancelToken) -> list[FrameStats]:
        """Two frames a second for the whole clip."""
        cancel.raise_if_cancelled()
        if self.error:
            raise self.error
        self.sources.append(source)
        face = Region(0.3, 0.25, 0.4, 0.2)
        return [
            FrameStats(index / 2, 100.0 + index % 7, 120.0, face, 0.5)
            for index in range(int(source.request.length * 2))
        ]

    def extract(self, source: FrameSource, time: float, target: Path) -> None:
        """Write a small file as the frame."""
        target.write_bytes(b"frame")


class FakeThumbnailRenderer:
    """Writes a small file instead of drawing, and remembers the words."""

    def __init__(self) -> None:
        """Nothing drawn yet."""
        self.drawn: list[tuple[TextLayout, list[str], int | None, Region | None]] = []
        self.error: StepFailedError | None = None

    def render(
        self,
        frame: Path,
        window: Region | None,
        layout: TextLayout,
        words: list[str],
        highlight: int | None,
        target: Path,
    ) -> None:
        """Record the request."""
        if self.error:
            raise self.error
        self.drawn.append((layout, words, highlight, window))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"jpeg")


class FakeMetrics:
    """Every letter is half as wide as the size is high."""

    def width(self, font: Font, text: str, size: int) -> float:
        """Width of a line."""
        return len(text) * size * 0.5

    def line_height(self, font: Font, size: int) -> float:
        """Height of a line."""
        return float(size)


class FakeGraphicsProbe:
    """A graphics card the test describes; none at all by default."""

    def __init__(
        self,
        gpu: GpuInfo | None = None,
        export: GpuPart | None = None,
        captions: GpuPart | None = None,
    ) -> None:
        """Take what the checks answer."""
        self.gpu = gpu
        self.export = export or GpuPart(GpuReason.NO_GPU)
        self.captions = captions or GpuPart(GpuReason.NO_GPU)
        self.checks = 0

    def read_gpu(self) -> GpuInfo | None:
        """The configured card."""
        return self.gpu

    def check_export(self) -> GpuPart:
        """The configured answer for encoding."""
        self.checks += 1
        return self.export

    def check_captions(self) -> GpuPart:
        """The configured answer for speech to text."""
        self.checks += 1
        return self.captions


def make_shorts(engine: Engine, slot: HeavySlot) -> ThumbnailService:
    """Shorts thumbnails on fakes, stored in the engine's database."""
    database_path = engine.folders.work / "jobs.db"
    return ThumbnailService(
        SqliteThumbnailRepository(database_path),
        FakeAnalyzer(),
        FakeThumbnailRenderer(),
        FakeMetrics(),
        SqliteJobRepository(database_path),
        SqliteAppSettingsRepository(database_path),
        engine.probe,
        engine.folders,
        slot,
    )


def make_runtime(
    engine: Engine, disk: FakeDisk | None = None, graphics: FakeGraphicsProbe | None = None
) -> Runtime:
    """A runtime (worker + broker) around a test engine; its worker uses the engine's runner.

    The search for moments runs on the fakes of `tests/moment_fakes.py`.

    The database lies in the engine's work folder, which is the app's data folder.
    """
    slot = HeavySlot()
    shorts = make_shorts(engine, slot)
    engine.runner._thumbnailer = shorts.make
    captions = CaptionService(
        SqliteCaptionRepository(engine.folders.work / "jobs.db"),
        engine.downloader,
        engine.probe,
        FakeAudio(),
        FakeModel(),
        FakeTranscriber(),
        engine.folders,
        slot,
    )
    previews = StylePreviewService(
        engine.downloader, engine.probe, engine.renderer, engine.folders, slot
    )
    # Imported here: the moment fakes build on the fakes of this module.
    from tests.moment_fakes import make_search

    search = make_search(engine, slot)
    chosen = SqliteStorageSettings(engine.folders.work / "jobs.db")
    space = disk or FakeDisk()
    storage = FolderService(
        chosen,
        engine.folders,
        FolderDefaults(engine.folders.work, engine.folders.output),
        LocalFolderSystem(),
        space,
        SqliteJobRepository(engine.folders.work / "jobs.db"),
        captions,
        previews,
        slot,
        also_busy=lambda: search.service.is_searching,
    )
    return Runtime(
        engine.folders,
        JobWorker(engine.runner, slot),
        EventBroker(),
        space,
        FakeThumbnails(),
        FakeOpener(),
        previews,
        captions,
        slot,
        storage,
        GraphicsService(graphics or FakeGraphicsProbe(), chosen),
        search.service,
        shorts,
    )


def link_source(duration: float = 3600, title: str = "My Talk") -> Source:
    """A YouTube-like link source."""
    return Source(
        id="s1",
        kind=SourceKind.LINK,
        title=title,
        duration_seconds=duration,
        url="https://www.youtube.com/watch?v=abc123",
        youtube_video_id="abc123",
        available_heights=(1080, 720),
        width=1920,
        height=1080,
    )


def file_source(path: Path, duration: float = 600) -> Source:
    """A local file source."""
    return Source(
        id="s2",
        kind=SourceKind.FILE,
        title="holiday",
        duration_seconds=duration,
        file_path=str(path),
        width=1920,
        height=1080,
    )


def make_job(
    source: Source,
    ranges: list[tuple[int, int]],
    mode: DownloadMode = DownloadMode.SECTIONS,
    output_mode: OutputMode = OutputMode.FIT_BLUR,
    keep: bool = False,
    job_id: str = "job1",
) -> Job:
    """A queued job with one clip per range."""
    settings = ClipSettings(source.id, output_mode=output_mode, crop_position=50)
    return Job(
        id=job_id,
        source=source,
        settings=settings,
        download_mode=mode,
        keep_downloads=keep,
        created_at="2026-12-03T10:00:00",
        clips=[
            ClipJob(f"{job_id}_c{n}", job_id, n, ClipRange(start, end))
            for n, (start, end) in enumerate(ranges, start=1)
        ],
    )


class FakeThumbnails:
    """Writes a tiny file as the picture and remembers what was asked."""

    def __init__(self) -> None:
        """Remember what was made and forgotten."""
        self.made: list[str] = []
        self.asked: list[tuple[float, float]] = []
        self.forgotten: list[str] = []
        self.fail = False

    def thumbnail(
        self, key: str, video: Path, duration: float, first_fraction: float = 0.5
    ) -> Path | None:
        """Write a stand-in picture, or none when told to fail."""
        if self.fail:
            return None
        self.made.append(key)
        self.asked.append((duration, first_fraction))
        path = video.parent / f"{key}.thumb.jpg"
        path.write_bytes(b"jpeg")
        return path

    def forget(self, key: str) -> None:
        """Remember the key."""
        self.forgotten.append(key)


class FakeOpener:
    """Remembers which folder was opened instead of starting Explorer."""

    def __init__(self) -> None:
        """Remember what was opened."""
        self.opened: list[tuple[Path, Path | None]] = []

    def open(self, folder: Path, select: Path | None = None) -> None:
        """Record the request instead of opening Explorer."""
        self.opened.append((folder, select))
