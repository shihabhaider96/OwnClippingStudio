"""Makes Shorts thumbnails: during a job, on request for older clips, and after every change.

Looking through a clip is heavy, so it happens in the job (which holds the heavy slot) or on this
service's own thread (which takes the slot). Drawing the words on one chosen frame takes well under
a second and happens in the request, like the frame preview of the Clips step.
"""

from __future__ import annotations

import logging
import shutil
import threading
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

from app.application.heavy_work import HeavySlot
from app.application.job_ports import (
    AppSettingsRepository,
    Cancelled,
    CancelToken,
    JobFolders,
    JobRepository,
    RenderRequest,
    StepFailedError,
)
from app.application.job_use_cases import GetJob
from app.application.result_use_cases import clip_file, find_clip
from app.application.source_ports import MediaProbe
from app.application.thumbnail_ports import (
    FrameAnalyzer,
    FrameSource,
    ThumbnailRenderer,
    ThumbnailRepository,
)
from app.domain.bad_words import mask_text
from app.domain.clip_settings import OutputMode
from app.domain.clip_style import ClipStyle
from app.domain.job import ClipJob, ClipStatus, Job, JobError
from app.domain.source import SourceError
from app.domain.style_layout import FontMetrics
from app.domain.template_catalog import IntroTemplate
from app.domain.thumbnail import (
    Design,
    ThumbnailError,
    ThumbnailErrorCode,
    ThumbnailRecord,
    ThumbnailTemplate,
    default_text,
    inside,
    key_word,
    layout_text,
    pick_frames,
    validate_design,
    with_error,
    zoom_window,
)

logger = logging.getLogger(__name__)


class ThumbnailStatus(StrEnum):
    """Where the thumbnail of a clip is."""

    NONE = "none"
    WAITING = "waiting"
    MAKING = "making"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ThumbnailView:
    """One clip's thumbnail as the screen shows it."""

    position: int
    status: ThumbnailStatus
    record: ThumbnailRecord | None
    # The words on the picture and the colored one.
    words: tuple[str, ...] = ()
    highlight: int | None = None


def thumbnail_path(clip: Path) -> Path:
    """The thumbnail that belongs to a clip: `<clip name>_thumbnail.jpg` next to it."""
    return clip.with_name(f"{clip.stem}_thumbnail.jpg")


def style_hook(style: ClipStyle) -> str:
    """The typed Hook text of the style, when that template is chosen."""
    return style.intro_text if style.intro is IntroTemplate.HOOK_TEXT else ""


def chosen_word(words: list[str], highlight: int | None) -> int | None:
    """The word to color: the person's, else the key word."""
    if highlight is None or highlight >= len(words):
        return key_word(words)
    return highlight


class ThumbnailService:
    """The one place that makes and changes thumbnails."""

    def __init__(
        self,
        repository: ThumbnailRepository,
        analyzer: FrameAnalyzer,
        renderer: ThumbnailRenderer,
        metrics: FontMetrics,
        jobs: JobRepository,
        app_settings: AppSettingsRepository,
        probe: MediaProbe,
        folders: JobFolders,
        slot: HeavySlot,
    ) -> None:
        """Wire the store, the tools, the folders and the slot shared with the jobs."""
        self._repository = repository
        self._analyzer = analyzer
        self._renderer = renderer
        self._metrics = metrics
        self._jobs = jobs
        self._app_settings = app_settings
        self._probe = probe
        self._folders = folders
        self._slot = slot
        self._condition = threading.Condition()
        # Waiting requests as `(job id, position)`, and the one being made.
        self._queue: list[tuple[str, int]] = []
        self._current: tuple[str, int] | None = None
        self._token = CancelToken()
        self._thread: threading.Thread | None = None
        self._stopping = False
        self._revision = 0
        # One picture is written at a time, so two changes never write the same file together.
        self._writing = threading.Lock()

    @property
    def is_busy(self) -> bool:
        """True while thumbnails are waiting or being made on this service's thread."""
        with self._condition:
            return bool(self._queue) or self._current is not None

    @property
    def revision(self) -> int:
        """Goes up with every change, so the progress stream knows when to send."""
        return self._revision

    def _changed(self) -> None:
        """Note that something the screen shows has changed."""
        with self._condition:
            self._revision += 1

    # -- reading --------------------------------------------------------------------------

    def views(self, job_id: str) -> list[ThumbnailView]:
        """The thumbnail of every finished clip of a job.

        Raises:
            JobError: `NOT_FOUND`.
        """
        job = GetJob(self._jobs).by_id(job_id)
        return [self._view(job, clip) for clip in job.clips if clip.status is ClipStatus.DONE]

    def _view(self, job: Job, clip: ClipJob) -> ThumbnailView:
        """One clip's thumbnail with its state."""
        record = self._repository.get(clip.id)
        with self._condition:
            waiting = (job.id, clip.position) in self._queue
            making = self._current == (job.id, clip.position)
        ready = record is not None and record.path is not None and Path(record.path).is_file()
        if making:
            status = ThumbnailStatus.MAKING
        elif waiting:
            status = ThumbnailStatus.WAITING
        elif record is not None and record.error:
            status = ThumbnailStatus.FAILED
        else:
            status = ThumbnailStatus.READY if ready else ThumbnailStatus.NONE
        if record is None:
            return ThumbnailView(clip.position, status, None)
        words = record.text.split()
        chosen = chosen_word(words, record.design.highlight)
        return ThumbnailView(clip.position, status, record, tuple(words), chosen)

    def file(self, job_id: str, position: int) -> Path:
        """The written thumbnail, only from a folder this app writes clips into.

        Raises:
            JobError: `NOT_FOUND` or `CLIP_NOT_FOUND`.
            ThumbnailError: `NOT_MADE`.
        """
        record = self._record(job_id, position)
        path = Path(record.path).resolve() if record.path else None
        if path is None or not path.is_file() or not self._folders.is_clip_location(path):
            raise ThumbnailError(ThumbnailErrorCode.NOT_MADE, f"{job_id}/{position}")
        return path

    def frame_file(self, job_id: str, position: int, index: int) -> Path:
        """One of the offered frames.

        Raises:
            JobError: `NOT_FOUND` or `CLIP_NOT_FOUND`.
            ThumbnailError: `NOT_MADE`.
        """
        record = self._record(job_id, position)
        path = self._frame(record.clip_id, index)
        if not 0 <= index < len(record.frames) or not path.is_file():
            raise ThumbnailError(ThumbnailErrorCode.NOT_MADE, f"{job_id}/{position}/{index}")
        return path

    def _record(self, job_id: str, position: int) -> ThumbnailRecord:
        """The stored record of a finished clip.

        Raises:
            ThumbnailError: `NOT_MADE`.
        """
        clip = find_clip(GetJob(self._jobs).by_id(job_id), position)
        record = self._repository.get(clip.id)
        if record is None or clip.status is not ClipStatus.DONE:
            raise ThumbnailError(ThumbnailErrorCode.NOT_MADE, f"{job_id}/{position}")
        return record

    def _frame(self, clip_id: str, index: int) -> Path:
        """Where an offered frame is kept."""
        return self._folders.shorts_frames / clip_id / f"{index}.jpg"

    # -- making ---------------------------------------------------------------------------

    def make(
        self, job: Job, clip: ClipJob, source: FrameSource, clip_path: Path, cancel: CancelToken
    ) -> None:
        """Find the frames of a clip and write its thumbnail. The caller holds the heavy slot.

        A thumbnail that cannot be made never fails the clip: the reason is stored and shown.

        Raises:
            Cancelled: when the work was stopped.
        """
        previous = self._repository.get(clip.id) or ThumbnailRecord(clip.id)
        fallback = default_text(clip.hook_text, style_hook(job.style), job.source.title)
        try:
            frames = pick_frames(self._analyzer.sample(source, cancel), source.request.length)
            folder = self._folders.shorts_frames / clip.id
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True, exist_ok=True)
            for index, frame in enumerate(frames):
                cancel.raise_if_cancelled()
                self._analyzer.extract(source, frame.time, self._frame(clip.id, index))
            self._write(
                replace(
                    previous,
                    frames=frames,
                    design=replace(previous.design, frame=0),
                    default_text=fallback,
                    path=str(thumbnail_path(clip_path)),
                    error=None,
                )
            )
        except Cancelled:
            raise
        except (StepFailedError, SourceError, OSError) as error:
            logger.warning("No thumbnail for clip %s: %s", clip.id, error)
            self._fail(previous, ThumbnailErrorCode.FRAMES_FAILED)
        except Exception:
            logger.exception("Thumbnail of clip %s crashed", clip.id)
            self._fail(previous, ThumbnailErrorCode.FRAMES_FAILED)

    def _fail(self, record: ThumbnailRecord, code: ThumbnailErrorCode) -> None:
        """Remember why the last attempt failed."""
        self._repository.save(with_error(record, code))
        self._changed()

    def _write(self, record: ThumbnailRecord) -> None:
        """Draw the chosen frame and words and store the record.

        Raises:
            StepFailedError: when FFmpeg fails.
        """
        assert record.path is not None
        design = record.design
        face = record.frames[design.frame].face
        window = None
        if design.template is ThumbnailTemplate.FACE_ZOOM:
            window = zoom_window(face)
            face = inside(face, window) if face else None
        layout = layout_text(record.text, design.template, face, self._metrics)
        words = record.text.split()
        highlight = chosen_word(words, design.highlight)
        if self._app_settings.hide_bad_words():
            # A masked word is as long as the word, so the layout measured above still fits.
            words = [mask_text(word) for word in words]
            lines = tuple(
                " ".join(mask_text(word) for word in line.split(" ")) for line in layout.block.lines
            )
            layout = replace(layout, block=replace(layout.block, lines=lines))
        with self._writing:
            self._renderer.render(
                self._frame(record.clip_id, design.frame),
                window,
                layout,
                [word.upper() for word in words],
                highlight,
                Path(record.path),
            )
            self._repository.save(replace(record, version=record.version + 1, error=None))
        self._changed()

    def change(self, job_id: str, position: int, design: Design) -> ThumbnailView:
        """Apply the person's choice and write the picture again.

        Raises:
            JobError: `NOT_FOUND`, `CLIP_NOT_FOUND` or `CLIP_NOT_READY`.
            ThumbnailError: `NOT_MADE`, `INVALID` or `RENDER_FAILED`.
        """
        job = GetJob(self._jobs).by_id(job_id)
        clip_file(job, position, self._folders)
        record = self._record(job_id, position)
        validate_design(design, len(record.frames))
        if not record.path or not self._frame(record.clip_id, design.frame).is_file():
            raise ThumbnailError(ThumbnailErrorCode.NOT_MADE, f"{job_id}/{position}")
        try:
            self._write(replace(record, design=design))
        except StepFailedError as error:
            raise ThumbnailError(ThumbnailErrorCode.RENDER_FAILED, error.detail) from error
        return self._view(job, find_clip(job, position))

    def forget(self, clip_id: str, clip_path: Path | None) -> None:
        """Delete everything of a clip's thumbnail (the clip is being deleted)."""
        record = self._repository.get(clip_id)
        paths = [Path(record.path)] if record and record.path else []
        if clip_path is not None:
            paths.append(thumbnail_path(clip_path))
        for path in paths:
            if self._folders.is_clip_location(path):
                path.unlink(missing_ok=True)
        shutil.rmtree(self._folders.shorts_frames / clip_id, ignore_errors=True)
        self._repository.delete(clip_id)
        self._changed()

    # -- older clips ----------------------------------------------------------------------

    def request(self, job_id: str, position: int | None = None) -> None:
        """Queue one clip (made again), or every finished clip that has no thumbnail yet.

        Raises:
            JobError: `NOT_FOUND`, `CLIP_NOT_FOUND` or `CLIP_NOT_READY`.
        """
        job = GetJob(self._jobs).by_id(job_id)
        if position is not None:
            clip_file(job, position, self._folders)
            positions = [position]
        else:
            positions = [
                view.position
                for view in self.views(job_id)
                if view.status in (ThumbnailStatus.NONE, ThumbnailStatus.FAILED)
            ]
        with self._condition:
            for number in positions:
                key = (job_id, number)
                if key not in self._queue and key != self._current:
                    self._queue.append(key)
            self._stopping = False
            if self._queue and self._thread is None:
                self._token = CancelToken()
                self._thread = threading.Thread(target=self._loop, name="thumbnails", daemon=True)
                self._thread.start()
            self._revision += 1
            self._condition.notify_all()

    def stop(self) -> None:
        """End the thread; what was waiting can be asked for again."""
        with self._condition:
            self._stopping = True
            self._queue.clear()
            thread, self._thread = self._thread, None
            self._condition.notify_all()
        self._token.interrupt()
        if thread is not None:
            thread.join(timeout=10)

    def _loop(self) -> None:
        """Make the waiting thumbnails one after another, until told to stop."""
        while True:
            with self._condition:
                while not self._queue and not self._stopping:
                    self._condition.wait()
                if self._stopping:
                    return
                job_id, position = self._current = self._queue.pop(0)
                self._revision += 1
            try:
                with self._slot.hold(self._token) as held:
                    if held:
                        self._make_from_file(job_id, position)
            except Cancelled:
                logger.info("Thumbnails stopped")
            except Exception:
                logger.exception("Thumbnail of %s/%s crashed", job_id, position)
            finally:
                with self._condition:
                    self._current = None
                    self._revision += 1

    def _make_from_file(self, job_id: str, position: int) -> None:
        """An older clip: its frames are taken from the finished video itself."""
        try:
            job = GetJob(self._jobs).by_id(job_id)
            clip = find_clip(job, position)
            path = clip_file(job, position, self._folders)
        except JobError as error:
            # The clip was deleted while it was waiting: there is nothing to show a reason on.
            logger.warning("No clip to take a thumbnail from: %s", error)
            return
        empty = self._repository.get(clip.id) or ThumbnailRecord(clip.id)
        try:
            info = self._probe.probe(str(path))
        except SourceError as error:
            logger.warning("Clip %s cannot be read: %s", clip.id, error.detail)
            self._fail(empty, ThumbnailErrorCode.CLIP_MISSING)
            return
        if not info.width or not info.height:
            self._fail(empty, ThumbnailErrorCode.CLIP_MISSING)
            return
        request = RenderRequest(
            input_path=path,
            output_path=path,
            start_offset=0.0,
            length=info.duration_seconds,
            mode=OutputMode.ORIGINAL,
            source_width=info.width,
            source_height=info.height,
            crop_path=None,
            position_offset=0.0,
        )
        self.make(job, clip, FrameSource(request), path, self._token)
