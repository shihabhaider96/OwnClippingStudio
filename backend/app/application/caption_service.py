"""Writes captions on its own background thread: the sound of each clip, then speech to text.

The stored session is the truth: lines are saved clip by clip, so closing the app only
interrupts the work and the next start continues with the clips that have no lines yet. Only the
Cancel button marks it cancelled. It shares the one heavy slot with clip jobs and previews.
"""

from __future__ import annotations

import logging
import shutil
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from app.application.caption_ports import (
    AudioExtractor,
    CaptionRepository,
    SpeechModel,
    SpeechSession,
    Transcriber,
)
from app.application.heavy_work import HeavySlot
from app.application.job_ports import (
    Cancelled,
    CancelToken,
    JobFolders,
    MediaDownloader,
    ProgressCallback,
    StepFailedError,
)
from app.application.job_runner import find_cached
from app.application.source_ports import MediaProbe
from app.domain.caption_job import CaptionProgress, CaptionSession, CaptionStage, CaptionStatus
from app.domain.caption_segmenter import segment
from app.domain.caption_settings import CaptionQuality
from app.domain.captions import CaptionLine, clean_words
from app.domain.clip_settings import ClipRange, whole_seconds
from app.domain.download_plan import cache_key, padded_range
from app.domain.source import SourceError, SourceKind

logger = logging.getLogger(__name__)

# Share of one clip's progress spent getting its sound; the rest is speech to text.
_AUDIO_SHARE = 0.3
_STOP_TIMEOUT_SECONDS = 10


class CaptionService:
    """Runs at most one caption job; starting another one replaces it."""

    def __init__(
        self,
        repository: CaptionRepository,
        downloader: MediaDownloader,
        probe: MediaProbe,
        audio: AudioExtractor,
        model: SpeechModel,
        transcriber: Transcriber,
        folders: JobFolders,
        slot: HeavySlot,
    ) -> None:
        """Wire the store, yt-dlp, ffprobe, FFmpeg, the model, speech to text and the slot."""
        self._repository = repository
        self._downloader = downloader
        self._probe = probe
        self._audio = audio
        self._model = model
        self._transcriber = transcriber
        self._folders = folders
        self._slot = slot
        # Guards the stored session: the worker, Cancel and the editor all change it.
        self.lock = threading.RLock()
        self._token: CancelToken | None = None
        self._thread: threading.Thread | None = None
        self._progress: CaptionProgress | None = None

    @property
    def folder(self) -> Path:
        """Where the sound files live while a job runs."""
        return self._folders.temp / "captions"

    @property
    def ready_models(self) -> tuple[CaptionQuality, ...]:
        """The caption qualities whose speech model is already on this PC."""
        return tuple(quality for quality in CaptionQuality if self._model.is_ready(quality))

    @property
    def is_writing(self) -> bool:
        """True while captions are queued or being written."""
        with self.lock:
            session = self._repository.current()
        return session is not None and session.status.is_active

    def progress(self) -> CaptionProgress | None:
        """How far the running job is, or `None`."""
        with self.lock:
            return self._progress

    def start(self, session: CaptionSession) -> None:
        """Replace whatever runs with this session and begin writing it."""
        self.cancel()
        self._join()
        with self.lock:
            self._repository.save(replace(session, status=CaptionStatus.QUEUED, error=None))
            self._launch()

    def resume(self) -> None:
        """After a restart: continue a job that was not finished."""
        with self.lock:
            session = self._repository.current()
            if session is not None and session.status.is_active:
                self._launch()

    def cancel(self) -> None:
        """The person stops the writing; clips that are finished keep their lines."""
        with self.lock:
            if self._token is not None:
                self._token.cancel()
            session = self._repository.current()
            if session is not None and session.status.is_active:
                self._repository.save(replace(session, status=CaptionStatus.CANCELLED))
            self._progress = None

    def stop(self) -> None:
        """The app is closing: stop the work but leave the job unfinished, so it resumes."""
        with self.lock:
            if self._token is not None:
                self._token.interrupt()
        self._join()

    def wait_until_idle(self, timeout: float) -> bool:
        """Block until nothing runs (used by tests); False on timeout."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return thread is None or not thread.is_alive()

    def _join(self) -> None:
        """Wait for the thread of a stopped job to end."""
        self.wait_until_idle(_STOP_TIMEOUT_SECONDS)

    def _launch(self) -> None:
        """Start the worker thread with a fresh token; the caller holds the lock."""
        token = CancelToken()
        self._token = token
        self._progress = None
        self._thread = threading.Thread(
            target=self._run, args=(token,), name="captions", daemon=True
        )
        self._thread.start()

    def _change(
        self, token: CancelToken, change: Callable[[CaptionSession], CaptionSession]
    ) -> None:
        """Change the stored session, unless this job was stopped meanwhile.

        Raises:
            Cancelled: when the job was stopped.
        """
        with self.lock:
            token.raise_if_cancelled()
            session = self._repository.current()
            if session is None:
                raise Cancelled
            self._repository.save(change(session))

    def _report(
        self, token: CancelToken, stage: CaptionStage, number: int, count: int, fraction: float
    ) -> None:
        """Remember how far the job is; `fraction` is the whole job (or the model), 0..1."""
        with self.lock:
            if not token.cancelled:
                percent = round(min(max(fraction, 0.0), 1.0) * 100, 1)
                self._progress = CaptionProgress(stage, number, count, percent)

    def _run(self, token: CancelToken) -> None:
        """Write the captions and record how it ended. An interrupted job stays unfinished."""
        try:
            with self.lock:
                session = self._repository.current()
            if session is None:
                return
            self._report(token, CaptionStage.WAITING, 1, len(session.ranges), 0.0)
            with self._slot.hold(token) as held:
                if not held:
                    return
                self._write(token, session)
            self._change(token, lambda s: replace(s, status=CaptionStatus.DONE))
        except Cancelled:
            logger.info("Caption job stopped")
        except StepFailedError as error:
            logger.warning("Captions failed: %s %s", error.code, error.detail)
            self._fail(token, error.code)
        except SourceError as error:
            logger.warning("Caption source unreadable: %s", error.detail)
            self._fail(token, "no_video")
        except Exception:
            logger.exception("Caption job crashed")
            self._fail(token, "unexpected")
        finally:
            shutil.rmtree(self.folder, ignore_errors=True)
            with self.lock:
                if self._token is token:
                    self._progress = None

    def _fail(self, token: CancelToken, code: str) -> None:
        """Record a failure, unless the job was stopped meanwhile."""
        with self.lock:
            if not token.cancelled:
                self._change(token, lambda s: replace(s, status=CaptionStatus.FAILED, error=code))

    def _write(self, token: CancelToken, session: CaptionSession) -> None:
        """Transcribe every clip that has no lines yet, saving after each one."""
        self._change(token, lambda s: replace(s, status=CaptionStatus.RUNNING))
        count = len(session.ranges)
        if not self._model.is_ready(session.quality):
            self._report(token, CaptionStage.DOWNLOADING_MODEL, 1, count, 0.0)
        model = self._model.ensure(
            session.quality,
            lambda done: self._report(token, CaptionStage.DOWNLOADING_MODEL, 1, count, done or 0.0),
            token,
        )
        with self._transcriber.open(model, session.language) as speech:
            for number, clip in enumerate(session.ranges, start=1):
                if not session.captions.has_clip(number):
                    lines = self._clip_lines(token, session, number, clip, speech)
                    self._store(token, number, lines)

    def _store(self, token: CancelToken, number: int, lines: list[CaptionLine]) -> None:
        """Save the lines of one finished clip."""
        self._change(
            token,
            lambda s: replace(
                s, captions=s.captions.with_lines(number, lines), revision=s.revision + 1
            ),
        )

    def _clip_lines(
        self,
        token: CancelToken,
        session: CaptionSession,
        number: int,
        clip: ClipRange,
        speech: SpeechSession,
    ) -> list[CaptionLine]:
        """Get the sound of one clip and turn it into caption lines (none when it is silent)."""
        count = len(session.ranges)

        def report(stage: CaptionStage, start: float, share: float) -> ProgressCallback:
            """A progress callback covering part of this clip's slice of the whole job."""
            return lambda done: self._report(
                token, stage, number, count, (number - 1 + start + share * (done or 0.0)) / count
            )

        getting = report(CaptionStage.GETTING_AUDIO, 0.0, _AUDIO_SHARE)
        getting(0.0)
        work = self.folder / f"clip{number}"
        work.mkdir(parents=True, exist_ok=True)
        try:
            media, offset = self._media(session, clip, work, getting, token)
            if not self._probe.probe(str(media)).has_audio:
                return []
            audio = work / "sound.wav"
            self._audio.extract(media, offset, float(clip.length), audio, token)
            transcribing = report(CaptionStage.TRANSCRIBING, _AUDIO_SHARE, 1 - _AUDIO_SHARE)
            transcribing(0.0)
            words = speech.transcribe(audio, transcribing, token)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return segment(clean_words(words, clip.length * 1000))

    def _media(
        self,
        session: CaptionSession,
        clip: ClipRange,
        work: Path,
        on_progress: ProgressCallback,
        token: CancelToken,
    ) -> tuple[Path, float]:
        """The file to take the sound from and where the clip starts in it.

        A local file or a kept download is read in place; otherwise only the sound of the clip
        (with the usual padding) is downloaded.
        """
        source = session.source
        if source.kind is SourceKind.FILE and source.file_path:
            return Path(source.file_path), float(clip.start)
        if not source.url:
            raise StepFailedError("unavailable", "The source has no link.")
        cached = find_cached(self._folders.cache, cache_key(source.youtube_video_id, source.url))
        if cached is not None:
            return cached, float(clip.start)
        section = padded_range(clip, whole_seconds(source.duration_seconds or 0))
        path = self._downloader.download_audio_section(
            source.url, section, work / "download", on_progress, token
        )
        return path, float(clip.start - section[0])
