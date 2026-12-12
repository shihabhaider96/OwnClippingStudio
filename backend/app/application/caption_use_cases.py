"""Use cases of the captions: read them, write them, type them and edit them."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.application.caption_ports import CaptionRepository
from app.application.caption_service import CaptionService
from app.application.job_ports import AppSettingsRepository
from app.application.moment_ports import TranscriptWords
from app.application.preview_ports import ClipSettingsRepository
from app.application.source_ports import SourceRepository
from app.application.style_ports import StyleRepository
from app.domain.bad_words import normalise
from app.domain.caption_editing import apply_edit
from app.domain.caption_job import (
    CaptionError,
    CaptionErrorCode,
    CaptionProgress,
    CaptionSession,
    CaptionStatus,
)
from app.domain.caption_segmenter import segment
from app.domain.caption_settings import CaptionQuality, CaptionSource
from app.domain.captions import (
    CaptionLine,
    Captions,
    CaptionWord,
    clean_words,
    fingerprint_of,
    is_outdated,
    video_key,
)
from app.domain.clip_settings import ClipRange, SplitMode, clips_of, whole_seconds
from app.domain.clip_style import ClipStyle
from app.domain.source import Source


def belongs_to(session: CaptionSession, source: Source) -> bool:
    """True when the stored captions were made for this video."""
    return video_key(session.source) == video_key(source)


def usable_captions(
    session: CaptionSession | None, source: Source, ranges: list[ClipRange]
) -> Captions | None:
    """The stored captions when they fit the current video and clips, else `None`."""
    if session is None or is_outdated(session.captions, video_key(source), ranges):
        return None
    return session.captions


def empty_session(source: Source, ranges: list[ClipRange], revision: int) -> CaptionSession:
    """A new set of captions without any lines, made for these clips."""
    return CaptionSession(
        source=source,
        ranges=tuple(ranges),
        captions=Captions(fingerprint_of(video_key(source), ranges)),
        revision=revision,
    )


def words_of(words: Sequence[CaptionWord], clip: ClipRange) -> list[CaptionWord]:
    """The words of a whole video that are spoken inside a clip, with times from its start."""
    inside = [
        CaptionWord(w.text, w.start_ms - clip.start_ms, w.end_ms - clip.start_ms)
        for w in words
        if clip.start_ms <= (w.start_ms + w.end_ms) // 2 < clip.end_ms
    ]
    return clean_words(inside, clip.length_ms)


@dataclass(frozen=True, slots=True)
class ClipLines:
    """One current clip and its lines."""

    clip_number: int
    length_ms: int
    lines: tuple[CaptionLine, ...]
    # Offensive words the person chose to show in this clip.
    unmasked: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CaptionsView:
    """Everything the Style step shows about captions."""

    ready_models: tuple[CaptionQuality, ...]
    quality: CaptionQuality = CaptionQuality.FAST
    status: CaptionStatus = CaptionStatus.IDLE
    error: str | None = None
    progress: CaptionProgress | None = None
    revision: int = 0
    # Captions exist for this video (they may be outdated).
    exists: bool = False
    outdated: bool = False
    # The current clips with their lines; empty while there are no captions that fit them.
    clips: tuple[ClipLines, ...] = ()
    # Offensive words are masked in the finished clips ("Hide bad words in captions").
    hide_bad_words: bool = True


class CaptionActions:
    """The caption requests of the API; they share the current video, its clips and the stores."""

    def __init__(
        self,
        sources: SourceRepository,
        settings: ClipSettingsRepository,
        styles: StyleRepository,
        captions: CaptionRepository,
        service: CaptionService,
        words: TranscriptWords,
        app_settings: AppSettingsRepository,
    ) -> None:
        """Wire the stores, the caption job, the saved transcripts and the app settings."""
        self._app_settings = app_settings
        self._sources = sources
        self._settings = settings
        self._styles = styles
        self._captions = captions
        self._service = service
        self._words = words

    def read(self) -> CaptionsView:
        """The captions of the current video; empty when no video or clips are chosen."""
        try:
            source, ranges = self._request()
        except CaptionError:
            return CaptionsView(self._service.ready_models)
        with self._service.lock:
            if usable_captions(self._captions.current(), source, ranges) is None:
                self._from_transcript(source, ranges)
        return self._view(source, ranges)

    def generate(self) -> CaptionsView:
        """Start writing captions for the current clips; earlier lines are replaced.

        Raises:
            CaptionError: `NO_SOURCE` or `NO_SETTINGS`.
        """
        source, ranges = self._request()
        style = self._styles.current(source.id) or ClipStyle()
        if not self._service.is_writing and self._from_transcript(source, ranges):
            return self._view(source, ranges)
        session = empty_session(source, ranges, self._next_revision())
        chosen = style.captions
        self._service.start(replace(session, language=chosen.language, quality=chosen.quality))
        return self._view(source, ranges)

    def cancel(self) -> CaptionsView:
        """Stop writing; clips that are finished keep their lines."""
        self._service.cancel()
        return self.read()

    def start_own(self) -> CaptionsView:
        """Make sure there is a set of captions for the current clips, so lines can be typed.

        Captions that fit the clips are kept; otherwise an empty set is started.

        Raises:
            CaptionError: `NO_SOURCE`, `NO_SETTINGS` or `JOB_RUNNING`.
        """
        source, ranges = self._request()
        with self._service.lock:
            self._refuse_while_writing(source)
            if usable_captions(self._captions.current(), source, ranges) is None:
                self._captions.save(empty_session(source, ranges, self._next_revision()))
        return self._view(source, ranges)

    def edit(self, clip_number: int, index: int | None, text: str, start_ms: int) -> CaptionsView:
        """Change, move, add (`index` is `None`) or remove (blank `text`) a line.

        Raises:
            CaptionError: `NO_SOURCE`, `NO_SETTINGS`, `JOB_RUNNING`, `OUTDATED` or
                `CLIP_NOT_FOUND`.
        """
        source, ranges = self._request()
        if not 1 <= clip_number <= len(ranges):
            raise CaptionError(CaptionErrorCode.CLIP_NOT_FOUND, str(clip_number))
        with self._service.lock:
            self._refuse_while_writing(source)
            session = self._captions.current()
            captions = usable_captions(session, source, ranges)
            if session is None or captions is None:
                raise CaptionError(CaptionErrorCode.OUTDATED)
            clip_ms = ranges[clip_number - 1].length_ms
            lines = apply_edit(captions.lines_of(clip_number), index, text, start_ms, clip_ms)
            self._captions.save(
                replace(
                    session,
                    captions=captions.with_lines(clip_number, lines),
                    revision=session.revision + 1,
                )
            )
        return self._view(source, ranges)

    def uncensor(self, clip_number: int, word: str, show: bool) -> CaptionsView:
        """Show an offensive word in the finished clip (`show`), or mask it again.

        Raises:
            CaptionError: `NO_SOURCE`, `NO_SETTINGS`, `JOB_RUNNING`, `OUTDATED` or
                `CLIP_NOT_FOUND`.
        """
        source, ranges = self._request()
        if not 1 <= clip_number <= len(ranges):
            raise CaptionError(CaptionErrorCode.CLIP_NOT_FOUND, str(clip_number))
        with self._service.lock:
            self._refuse_while_writing(source)
            session = self._captions.current()
            captions = usable_captions(session, source, ranges)
            if session is None or captions is None:
                raise CaptionError(CaptionErrorCode.OUTDATED)
            self._captions.save(
                replace(
                    session,
                    captions=captions.with_unmasked(clip_number, normalise(word), show),
                    revision=session.revision + 1,
                )
            )
        return self._view(source, ranges)

    def _from_transcript(self, source: Source, ranges: list[ClipRange]) -> bool:
        """Captions of found moments are cut from the video's saved transcript, ready to edit.

        Returns False when the clips are no moments, captions are being written, the person types
        their own, or there is no transcript in the chosen language.
        """
        settings = self._settings.current()
        if settings is None or settings.split_mode is not SplitMode.MOMENTS:
            return False
        chosen = (self._styles.current(source.id) or ClipStyle()).captions
        stored = self._captions.current()
        writing = stored is not None and stored.status.is_active
        if writing or chosen.source is not CaptionSource.AUTO:
            return False
        words = self._words.words(video_key(source), chosen.language.code)
        if words is None:
            return False
        session = empty_session(source, ranges, self._next_revision())
        captions = session.captions
        for number, clip in enumerate(ranges, start=1):
            captions = captions.with_lines(number, segment(words_of(words, clip)))
        self._captions.save(
            replace(
                session,
                captions=captions,
                status=CaptionStatus.DONE,
                language=chosen.language,
                quality=chosen.quality,
            )
        )
        return True

    def _request(self) -> tuple[Source, list[ClipRange]]:
        """The current video and the clips chosen for it.

        Raises:
            CaptionError: `NO_SOURCE` or `NO_SETTINGS`.
        """
        source = self._sources.current()
        if source is None or not source.is_clippable or not source.duration_seconds:
            raise CaptionError(CaptionErrorCode.NO_SOURCE)
        settings = self._settings.current()
        if settings is None or settings.source_id != source.id:
            raise CaptionError(CaptionErrorCode.NO_SETTINGS)
        ranges = clips_of(settings, whole_seconds(source.duration_seconds))
        if not ranges:
            raise CaptionError(CaptionErrorCode.NO_SETTINGS, "There are no clips.")
        return source, ranges

    def _view(self, source: Source, ranges: list[ClipRange]) -> CaptionsView:
        """The stored captions seen from the current video and clips."""
        with self._service.lock:
            session = self._captions.current()
            progress = self._service.progress()
        ready = self._service.ready_models
        if session is None or not belongs_to(session, source):
            return CaptionsView(ready)
        captions = usable_captions(session, source, ranges)
        clips: tuple[ClipLines, ...] = ()
        if captions is not None:
            clips = tuple(
                ClipLines(
                    number, clip.length_ms, captions.lines_of(number), captions.unmasked_of(number)
                )
                for number, clip in enumerate(ranges, start=1)
            )
        return CaptionsView(
            ready_models=ready,
            quality=session.quality,
            status=session.status,
            error=session.error,
            progress=progress if session.status.is_active else None,
            revision=session.revision,
            exists=True,
            outdated=captions is None,
            clips=clips,
            hide_bad_words=self._app_settings.hide_bad_words(),
        )

    def _next_revision(self) -> int:
        """A revision larger than any seen before."""
        session = self._captions.current()
        return 1 if session is None else session.revision + 1

    def _refuse_while_writing(self, source: Source) -> None:
        """Lines must not change under the job that writes them.

        Raises:
            CaptionError: `JOB_RUNNING`.
        """
        session = self._captions.current()
        if session is not None and belongs_to(session, source) and session.status.is_active:
            raise CaptionError(CaptionErrorCode.JOB_RUNNING)
