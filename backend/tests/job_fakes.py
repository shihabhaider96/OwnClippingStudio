"""Fake ports for the processing-engine tests: no yt-dlp, FFmpeg or face finder is run."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.application.clip_pipeline import AcquireMedia, ClipPipeline, FindSpeaker, RenderClip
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
from app.domain.clip_settings import ClipRange, ClipSettings, OutputMode
from app.domain.crop_path import SubjectSample
from app.domain.download_plan import DownloadMode
from app.domain.job import ClipJob, Job, ProgressEvent
from app.domain.source import Source, SourceKind
from app.infrastructure.event_broker import EventBroker
from app.runtime import Runtime


class FakeDownloader:
    """Writes small files instead of downloading."""

    def __init__(self) -> None:
        self.sections: list[tuple[str, tuple[int, int]]] = []
        self.full: list[str] = []
        self.error: StepFailedError | None = None
        self.fail_section_starting: int | None = None
        self.ticks = 1

    def download_section(
        self,
        url: str,
        section: tuple[int, int],
        target_stem: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> Path:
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
        self.size = (1920, 1080)

    def probe(self, path: str) -> MediaFileInfo:
        return MediaFileInfo(100.0, True, self.size[0], self.size[1])


class FakeFinder:
    """Returns canned speaker samples."""

    def __init__(self, centers: list[float | None] | None = None) -> None:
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
        self.calls.append((media, start_offset, length, size))
        return [SubjectSample(i * 400, c) for i, c in enumerate(self.centers)]


class FakeRenderer:
    """Writes the output file; can fail or be cancelled on chosen clips."""

    def __init__(self) -> None:
        self.requests: list[RenderRequest] = []
        self.fail_on: set[int] = set()
        self.cancel_on: int | None = None
        self.ticks = 1

    def render(
        self, request: RenderRequest, on_progress: ProgressCallback, cancel: CancelToken
    ) -> None:
        number = len(self.requests) + 1
        self.requests.append(request)
        request.output_path.write_bytes(b"half")
        for step in range(self.ticks):
            on_progress((step + 1) / self.ticks)
        if self.cancel_on == number:
            cancel.cancel()
            raise Cancelled
        if number in self.fail_on:
            raise StepFailedError("ffmpeg_failed", "boom")
        request.output_path.write_bytes(b"clip")


@dataclass
class FakeDisk:
    """Free space the test chooses."""

    free: int = 10**15
    same: bool = True

    def free_bytes(self, folder: Path) -> int:
        return self.free

    def same_drive(self, first: Path, second: Path) -> bool:
        return self.same


@dataclass
class Collector:
    """Remembers every event it was given."""

    events: list[ProgressEvent] = field(default_factory=list)

    def publish(self, event: ProgressEvent) -> None:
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
    from app.infrastructure.job_repository import SqliteJobRepository

    folders = JobFolders(tmp_path / "temp", tmp_path / "cache", tmp_path / "out")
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


def make_runtime(engine: Engine, disk: FakeDisk | None = None) -> Runtime:
    """A runtime (worker + broker) around a test engine; its worker uses the engine's runner."""
    slot = HeavySlot()
    return Runtime(
        engine.folders,
        JobWorker(engine.runner, slot),
        EventBroker(),
        disk or FakeDisk(),
        FakeThumbnails(),
        FakeOpener(),
        StylePreviewService(engine.downloader, engine.probe, engine.renderer, engine.folders, slot),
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
            ClipJob(f"c{n}", job_id, n, ClipRange(start, end))
            for n, (start, end) in enumerate(ranges, start=1)
        ],
    )


class FakeThumbnails:
    """Writes a tiny file as the picture and remembers what was asked."""

    def __init__(self) -> None:
        self.made: list[str] = []
        self.asked: list[tuple[float, float]] = []
        self.forgotten: list[str] = []
        self.fail = False

    def thumbnail(
        self, key: str, video: Path, duration: float, first_fraction: float = 0.5
    ) -> Path | None:
        if self.fail:
            return None
        self.made.append(key)
        self.asked.append((duration, first_fraction))
        path = video.parent / f"{key}.thumb.jpg"
        path.write_bytes(b"jpeg")
        return path

    def forget(self, key: str) -> None:
        self.forgotten.append(key)


class FakeOpener:
    """Remembers which folder was opened instead of starting Explorer."""

    def __init__(self) -> None:
        self.opened: list[tuple[Path, Path | None]] = []

    def open(self, folder: Path, select: Path | None = None) -> None:
        self.opened.append((folder, select))
