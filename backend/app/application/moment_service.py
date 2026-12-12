"""Runs the search for moments on its own background thread.

The stored session is the truth and everything is saved as it is made, so closing the app only
interrupts the search and the next start continues it. It shares the one heavy slot with clip jobs,
captions and previews, and the language model is only loaded after speech to text has ended, so
the two never compete for the graphics card.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from app.application.caption_ports import SpeechModel
from app.application.heavy_work import HeavySlot
from app.application.job_ports import Cancelled, CancelToken, StepFailedError
from app.application.moment_judging import (
    Material,
    choose_for_review,
    read_windows,
    result,
    review_candidates,
)
from app.application.moment_listening import Listening
from app.application.moment_ports import (
    LanguageModel,
    ModelPaths,
    MomentModels,
    MomentRepository,
    RateRepository,
    ReplaySource,
    ResultRepository,
    TranscriptRepository,
)
from app.domain.caption_settings import CaptionQuality
from app.domain.captions import video_key
from app.domain.moment_job import (
    MomentProgress,
    MomentSession,
    MomentStage,
    MomentStatus,
    Rates,
    SearchWork,
    Transcript,
    TranscriptKey,
    default_rates,
    overall_percent,
)
from app.domain.moment_prompt import PROMPT_VERSION
from app.domain.moment_signals import ReplaySegment, parse_replays
from app.domain.source import SourceError, SourceKind

logger = logging.getLogger(__name__)

_STOP_TIMEOUT_SECONDS = 15
# Measurements from less video than this say little about a long one.
_SHORTEST_MEASURED_SECONDS = 300


def rate_name(quality: CaptionQuality, language: str, on_card: bool) -> str:
    """The name measurements are stored under."""
    return f"{quality.value}.{language}.{'card' if on_card else 'processor'}"


def transcript_key(session: MomentSession) -> TranscriptKey:
    """The transcript a search reads."""
    return TranscriptKey(video_key(session.source), session.quality, session.language)


@dataclass(slots=True)
class SearchTools:
    """What a search is made of."""

    repository: MomentRepository
    transcripts: TranscriptRepository
    speech_models: SpeechModel
    models: MomentModels
    listening: Listening
    language_model: LanguageModel
    replays: ReplaySource
    rates: RateRepository
    results: ResultRepository
    # True while the graphics card is used for this kind of work.
    on_card: Callable[[], bool]


class MomentService:
    """Runs at most one search; starting another one replaces it."""

    def __init__(self, tools: SearchTools, slot: HeavySlot) -> None:
        """Wire the tools and the slot shared with the other heavy work."""
        self.tools = tools
        self._slot = slot
        # Guards the stored session: the worker, Cancel and the list's edits all change it.
        self.lock = threading.RLock()
        self._token: CancelToken | None = None
        self._thread: threading.Thread | None = None
        self._progress: MomentProgress | None = None

    @property
    def is_searching(self) -> bool:
        """True while a search is queued or running."""
        with self.lock:
            session = self.tools.repository.current()
        return session is not None and session.status.is_active

    def progress(self) -> MomentProgress | None:
        """How far the running search is, or `None`."""
        with self.lock:
            return self._progress

    def start(self, session: MomentSession) -> None:
        """Replace whatever runs with this search and begin it."""
        self.cancel()
        self.wait_until_idle(_STOP_TIMEOUT_SECONDS)
        with self.lock:
            self.tools.repository.save(replace(session, status=MomentStatus.QUEUED, error=None))
            self._launch()

    def restore(self, session: MomentSession) -> None:
        """Show a result that was kept earlier instead of searching again."""
        self.cancel()
        self.wait_until_idle(_STOP_TIMEOUT_SECONDS)
        with self.lock:
            self.tools.repository.save(session)

    def resume(self) -> None:
        """After a restart: continue a search that was not finished."""
        with self.lock:
            session = self.tools.repository.current()
            if session is not None and session.status.is_active:
                self._launch()

    def cancel(self) -> None:
        """The person stops the search; what was transcribed stays saved."""
        with self.lock:
            if self._token is not None:
                self._token.cancel()
            session = self.tools.repository.current()
            if session is not None and session.status.is_active:
                self.tools.repository.save(
                    replace(session, status=MomentStatus.CANCELLED, revision=session.revision + 1)
                )
            self._progress = None

    def stop(self) -> None:
        """The app is closing: stop the work but leave the search unfinished, so it resumes."""
        with self.lock:
            if self._token is not None:
                self._token.interrupt()
        self.wait_until_idle(_STOP_TIMEOUT_SECONDS)

    def wait_until_idle(self, timeout: float) -> bool:
        """Block until nothing runs; False on timeout."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return thread is None or not thread.is_alive()

    def _launch(self) -> None:
        """Start the worker thread with a fresh token; the caller holds the lock."""
        token = CancelToken()
        self._token = token
        self._progress = None
        self._thread = threading.Thread(
            target=self._run, args=(token,), name="moments", daemon=True
        )
        self._thread.start()

    def _change(
        self, token: CancelToken, change: Callable[[MomentSession], MomentSession]
    ) -> MomentSession:
        """Change the stored session, unless this search was stopped meanwhile.

        Raises:
            Cancelled: when it was stopped.
        """
        with self.lock:
            token.raise_if_cancelled()
            session = self.tools.repository.current()
            if session is None:
                raise Cancelled
            changed = change(session)
            self.tools.repository.save(changed)
            return changed

    def _report(self, token: CancelToken, stage: MomentStage, fraction: float) -> None:
        """Remember how far the search is."""
        with self.lock:
            if token.cancelled:
                return
            if stage in (MomentStage.WAITING, MomentStage.DOWNLOADING_MODELS):
                percent = round(min(max(fraction, 0.0), 1.0) * 100, 1)
            else:
                percent = overall_percent(stage, fraction)
            self._progress = MomentProgress(stage, percent)

    def _run(self, token: CancelToken) -> None:
        """Search and record how it ended. An interrupted search stays unfinished."""
        try:
            with self.lock:
                session = self.tools.repository.current()
            if session is None:
                return
            self._report(token, MomentStage.WAITING, 0.0)
            with self._slot.hold(token) as held:
                if not held:
                    return
                self._search(token, session)
        except Cancelled:
            logger.info("Moment search stopped")
        except StepFailedError as error:
            logger.warning("Moment search failed: %s %s", error.code, error.detail)
            self._fail(token, error.code)
        except SourceError as error:
            logger.warning("Moment source unreadable: %s", error.detail)
            self._fail(token, "no_video")
        except Exception:
            logger.exception("Moment search crashed")
            self._fail(token, "unexpected")
        finally:
            with self.lock:
                if self._token is token:
                    self._progress = None

    def _fail(self, token: CancelToken, code: str) -> None:
        """Record a failure, unless the search was stopped meanwhile."""
        with self.lock:
            if not token.cancelled:
                self._change(
                    token,
                    lambda s: replace(
                        s, status=MomentStatus.FAILED, error=code, revision=s.revision + 1
                    ),
                )

    def _search(self, token: CancelToken, session: MomentSession) -> None:
        """All steps; each one is skipped when its result is already saved."""
        tools = self.tools
        session = self._change(token, lambda s: replace(s, status=MomentStatus.RUNNING))
        speech_model, paths = self._models(token, session)

        def report(stage: MomentStage, fraction: float) -> None:
            """Progress of the search."""
            self._report(token, stage, fraction)

        key = transcript_key(session)
        saved = tools.transcripts.get(key) or Transcript(key)
        fresh = saved.pieces_done == 0
        began = time.monotonic()
        transcript = tools.listening.run(
            session.source, saved, speech_model, paths.sound_model, report, token
        )
        listened = time.monotonic() - began if fresh else None
        if session.work.replays is None:
            replays = self._replays(session)
            session = self._change(
                token, lambda s: replace(s, work=replace(s.work, replays=replays))
            )
        material = Material.of(session, transcript)
        fresh = session.work.windows_done == 0
        report(MomentStage.FINDING, 0.0)
        began = time.monotonic()

        def save(work: SearchWork) -> None:
            """Keep what the model has answered so far."""
            self._change(token, lambda s: replace(s, work=work))

        with tools.language_model.open(paths, token, session.variation) as model:
            work = read_windows(model, material, session.work, save, report, token)
            if work.to_review is None:
                work = replace(work, to_review=choose_for_review(material, work.candidates))
                save(work)
            work = review_candidates(model, material, work, save, report, token)
        judged = time.monotonic() - began if fresh else None
        self._measure(session, listened, judged)
        tools.results.save(key, PROMPT_VERSION, work)
        self._change(
            token,
            lambda s: replace(
                s,
                status=MomentStatus.DONE,
                moments=result(work, show_more=s.show_more),
                work=work,
                revision=s.revision + 1,
            ),
        )

    def _models(self, token: CancelToken, session: MomentSession) -> tuple[Path, ModelPaths]:
        """Download whatever is missing (the person agreed when the search was started)."""

        def downloading(share: float, start: float) -> Callable[[float | None], None]:
            """Progress of one of the two downloads."""
            return lambda done: self._report(
                token, MomentStage.DOWNLOADING_MODELS, start + share * (done or 0.0)
            )

        speech_ready = self.tools.speech_models.is_ready(session.quality)
        if not speech_ready or self.tools.models.missing():
            self._report(token, MomentStage.DOWNLOADING_MODELS, 0.0)
        speech = self.tools.speech_models.ensure(session.quality, downloading(0.2, 0.0), token)
        return speech, self.tools.models.ensure(downloading(0.8, 0.2), token)

    def _replays(self, session: MomentSession) -> tuple[ReplaySegment, ...]:
        """The "Most replayed" data of a link; a video without it just goes without."""
        source = session.source
        if source.kind is not SourceKind.LINK or not source.url:
            return ()
        try:
            return tuple(parse_replays(self.tools.replays.read(source.url).get("heatmap")))
        except SourceError as error:
            logger.warning("No replay data: %s", error.detail)
            return ()

    def _measure(
        self, session: MomentSession, listened: float | None, judged: float | None
    ) -> None:
        """Remember how fast this PC was, for the next estimate (only uninterrupted stages)."""
        duration = float(session.source.duration_seconds or 0)
        if duration < _SHORTEST_MEASURED_SECONDS:
            return
        on_card = self.tools.on_card()
        name = rate_name(session.quality, session.language.value, on_card)
        rates = self.tools.rates.rates(name) or default_rates(
            session.quality, session.language, on_card
        )
        hours = duration / 3600
        if listened is not None:
            rates = Rates(listened / hours, rates.model)
        if judged is not None:
            rates = Rates(rates.speech, judged / hours)
        self.tools.rates.save_rates(name, rates)
