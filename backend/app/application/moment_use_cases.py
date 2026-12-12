"""Use cases of "Find moments": read the list, search, stop, pick, adjust and reuse the words."""

from __future__ import annotations

import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from app.application.job_ports import DiskSpace, JobFolders
from app.application.moment_judging import first_words, result, short_hook
from app.application.moment_ports import Download, TranscriptRepository
from app.application.moment_service import MomentService, rate_name, transcript_key
from app.application.source_ports import SourceRepository
from app.application.style_preview import StylePreviewService
from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.captions import CaptionWord, video_key
from app.domain.clip_settings import ClipRange, ClipSettings, SplitMode
from app.domain.clip_style import ClipStyle
from app.domain.cold_open import cold_open_range
from app.domain.moment_job import (
    MomentError,
    MomentErrorCode,
    MomentProgress,
    MomentSession,
    MomentStatus,
    SearchWork,
    TranscriptKey,
    default_rates,
    estimate_seconds,
)
from app.domain.moment_prompt import PROMPT_VERSION
from app.domain.moments import MAX_ADJUSTED_MS, MIN_ADJUSTED_MS, Moment, cut_times, reranked
from app.domain.sentences import Sentence, split_sentences
from app.domain.source import Source, SourceKind

# Rough bytes per second of video: the downloaded sound and the 16 kHz WAV file made from it.
_DOWNLOAD_BYTES_PER_SECOND = 20_000
_WAV_BYTES_PER_SECOND = 32_000
_SPACE_MARGIN_BYTES = 500_000_000


@dataclass(frozen=True, slots=True)
class MomentsView:
    """Everything the Find moments screen shows about the current video."""

    # `None` while this video was never searched.
    status: MomentStatus | None
    error: str | None
    progress: MomentProgress | None
    revision: int
    # The choices of the stored search, or what a new one starts with.
    language: CaptionLanguage
    quality: CaptionQuality
    # The language the words turned out to be in.
    spoken: str | None
    moments: tuple[Moment, ...]
    # For the choices asked about: how long a search takes and what it downloads first.
    estimate_seconds: int
    downloads: tuple[Download, ...]
    on_card: bool
    # "Show more moments" is on: the score limit of the list is lowered.
    show_more: bool = False


class SavedWords:
    """The words of saved transcripts, for captions of moments."""

    def __init__(self, transcripts: TranscriptRepository) -> None:
        """Wire the store."""
        self._transcripts = transcripts

    def words(self, video: str, language: str | None) -> Sequence[CaptionWord] | None:
        """The newest finished transcript of a video in `language` (`None` = any)."""
        for transcript in self._transcripts.complete_for(video):
            if language is None or transcript.spoken == language:
                return transcript.words
        return None


class MomentActions:
    """The requests of the Find moments screen."""

    def __init__(
        self,
        sources: SourceRepository,
        service: MomentService,
        folders: JobFolders,
        disk: DiskSpace,
        previews: StylePreviewService,
        defaults: Callable[[str], tuple[CaptionLanguage, CaptionQuality]],
    ) -> None:
        """Wire the video, the search, the disk and the choices a video starts with."""
        self._sources = sources
        self._service = service
        self._tools = service.tools
        self._folders = folders
        self._disk = disk
        self._previews = previews
        self._defaults = defaults

    def read(
        self, language: CaptionLanguage | None = None, quality: CaptionQuality | None = None
    ) -> MomentsView:
        """The search of the current video; the estimate is for the given (or stored) choices."""
        source = self._source()
        with self._service.lock:
            session = self._session(source)
            progress = self._service.progress()
        start_language, start_quality = (
            (session.language, session.quality) if session else self._defaults(source.id)
        )
        chosen_language = language or start_language
        chosen_quality = quality or start_quality
        on_card = self._tools.on_card()
        key = TranscriptKey(video_key(source), chosen_quality, chosen_language)
        saved = self._tools.transcripts.get(key)
        rates = self._tools.rates.rates(
            rate_name(chosen_quality, chosen_language.value, on_card)
        ) or default_rates(chosen_quality, chosen_language, on_card)
        estimate = estimate_seconds(
            source.duration_seconds or 0,
            rates,
            needs_download=source.kind is SourceKind.LINK,
            has_transcript=saved is not None and saved.is_complete,
        )
        status = session.status if session else None
        return MomentsView(
            status=status,
            error=session.error if session else None,
            progress=progress if status is not None and status.is_active else None,
            revision=session.revision if session else 0,
            language=chosen_language,
            quality=chosen_quality,
            spoken=saved.spoken if saved else None,
            moments=session.moments if session else (),
            estimate_seconds=estimate,
            downloads=tuple(self._downloads(chosen_quality)),
            on_card=on_card,
            show_more=session.show_more if session else False,
        )

    def find(
        self,
        language: CaptionLanguage,
        quality: CaptionQuality,
        *,
        allow_download: bool,
        fresh: bool = False,
    ) -> MomentsView:
        """Start searching the current video.

        A stopped or failed search with the same choices continues where it was. A video that was
        searched before with the same choices shows its kept result, so it gives the same moments
        every time. `fresh` ("Search again") ignores the kept result and asks the model for another
        variation on purpose.

        Raises:
            MomentError: `NO_SOURCE`, `CONSENT_NEEDED` or `NOT_ENOUGH_SPACE`.
        """
        source = self._source()
        with self._service.lock:
            stored = self._tools.repository.current()
        previous = self._session(source)
        same = previous is not None and (previous.language, previous.quality) == (language, quality)
        if previous is not None and same and previous.status.is_active:
            return self.read()
        resumable = previous is not None and same and previous.status is not MomentStatus.DONE
        revision = (stored.revision if stored else 0) + 1
        key = TranscriptKey(video_key(source), quality, language)
        kept = None if fresh or resumable else self._tools.results.get(key, PROMPT_VERSION)
        if kept is not None:
            self._service.restore(
                MomentSession(
                    source=source,
                    language=language,
                    quality=quality,
                    status=MomentStatus.DONE,
                    revision=revision,
                    work=kept,
                    moments=result(kept),
                )
            )
            return self.read()
        downloads = self._downloads(quality)
        if downloads and not allow_download:
            raise MomentError(MomentErrorCode.CONSENT_NEEDED)
        self._check_space(source, language, quality, downloads)
        work = previous.work if previous is not None and resumable and not fresh else SearchWork()
        variation = secrets.randbelow(1_000_000) + 1 if fresh else 0
        if resumable and previous is not None and not fresh:
            variation = previous.variation
        self._previews.cancel()
        self._service.start(
            MomentSession(
                source=source,
                language=language,
                quality=quality,
                revision=revision,
                work=work,
                variation=variation,
            )
        )
        return self.read()

    def cancel(self) -> MomentsView:
        """Stop the search."""
        self._service.cancel()
        return self.read()

    def select(self, ids: Sequence[str] | None, selected: bool) -> MomentsView:
        """Tick or untick moments; `ids` of `None` means all of them.

        Raises:
            MomentError: `NO_SOURCE`, `RUNNING` or `NOT_FOUND`.
        """
        with self._service.lock:
            session = self._finished()
            known = {moment.id for moment in session.moments}
            wanted = known if ids is None else set(ids)
            if not wanted <= known:
                raise MomentError(MomentErrorCode.NOT_FOUND, ", ".join(sorted(wanted - known)))
            moments = tuple(
                replace(m, selected=selected) if m.id in wanted else m for m in session.moments
            )
            self._store(session, moments)
        return self.read()

    def show_more(self, enabled: bool) -> MomentsView:
        """Lower the score limit of the list ("Show more moments") or put it back.

        What the person ticked or edited stays on the moments that are still listed.

        Raises:
            MomentError: `NO_SOURCE`, `RUNNING` or `NOT_FOUND`.
        """
        with self._service.lock:
            session = self._finished()
            moments = reranked(session.moments, session.work.checked, show_more=enabled)
            self._tools.repository.save(
                replace(
                    session,
                    moments=tuple(moments),
                    show_more=enabled,
                    revision=session.revision + 1,
                )
            )
        return self.read()

    def adjust(
        self, moment_id: str, first: int | None, last: int | None, hook: str | None
    ) -> MomentsView:
        """Move a moment to other sentences and/or change its hook line.

        Raises:
            MomentError: `NO_SOURCE`, `RUNNING`, `NOT_FOUND` or `BAD_RANGE`.
        """
        with self._service.lock:
            session = self._finished()
            moment = next((m for m in session.moments if m.id == moment_id), None)
            if moment is None:
                raise MomentError(MomentErrorCode.NOT_FOUND, moment_id)
            if first is not None or last is not None:
                moment = self._moved(
                    session,
                    moment,
                    moment.first if first is None else first,
                    moment.last if last is None else last,
                )
            if hook is not None:
                moment = replace(moment, hook=short_hook(" ".join(hook.split())))
            self._store(session, tuple(moment if m.id == moment_id else m for m in session.moments))
        return self.read()

    def sentences(self) -> list[Sentence]:
        """The sentences of the searched video: where a moment may start and end."""
        source = self._source()
        session = self._session(source)
        if session is None:
            return []
        transcript = self._tools.transcripts.get(transcript_key(session))
        return split_sentences(transcript.words) if transcript else []

    def _moved(self, session: MomentSession, moment: Moment, first: int, last: int) -> Moment:
        """`moment` spanning the sentences `first` to `last`.

        Raises:
            MomentError: `BAD_RANGE`.
        """
        transcript = self._tools.transcripts.get(transcript_key(session))
        words = transcript.words if transcript else ()
        sentences = split_sentences(words)
        if not 0 <= first <= last < len(sentences):
            raise MomentError(MomentErrorCode.BAD_RANGE, f"{first}-{last}")
        duration_ms = round((session.source.duration_seconds or 0) * 1000)
        start, end = cut_times(words, sentences, first, last, duration_ms)
        if not MIN_ADJUSTED_MS <= end - start <= MAX_ADJUSTED_MS:
            raise MomentError(MomentErrorCode.BAD_RANGE, f"{end - start} ms")
        punch = moment.punch if first <= moment.punch <= last else first
        return replace(
            moment,
            first=first,
            last=last,
            start_ms=start,
            end_ms=end,
            punch=punch,
            first_words=first_words(words, sentences[first]),
            cold_open=cold_open_range(words, sentences[punch].first_word, (start, end)),
        )

    def _store(self, session: MomentSession, moments: tuple[Moment, ...]) -> None:
        """Save an edited list."""
        self._tools.repository.save(
            replace(session, moments=moments, revision=session.revision + 1)
        )

    def _source(self) -> Source:
        """The current video.

        Raises:
            MomentError: `NO_SOURCE`.
        """
        source = self._sources.current()
        if source is None or not source.is_clippable or not source.duration_seconds:
            raise MomentError(MomentErrorCode.NO_SOURCE)
        return source

    def _session(self, source: Source) -> MomentSession | None:
        """The stored search when it is of this video."""
        session = self._tools.repository.current()
        if session is None or video_key(session.source) != video_key(source):
            return None
        return session

    def _finished(self) -> MomentSession:
        """The finished search of the current video, ready to be edited.

        Raises:
            MomentError: `NO_SOURCE`, `RUNNING` or `NOT_FOUND`.
        """
        session = self._session(self._source())
        if session is None:
            raise MomentError(MomentErrorCode.NOT_FOUND, "This video was not searched.")
        if session.status.is_active:
            raise MomentError(MomentErrorCode.RUNNING)
        return session

    def _downloads(self, quality: CaptionQuality) -> list[Download]:
        """What has to be fetched before a search with this speech model."""
        speech = self._tools.speech_models.missing_bytes(quality)
        downloads = [Download("speech", speech)] if speech else []
        return [*downloads, *self._tools.models.missing()]

    def _check_space(
        self,
        source: Source,
        language: CaptionLanguage,
        quality: CaptionQuality,
        downloads: Sequence[Download],
    ) -> None:
        """Refuse a search whose files will not fit.

        Raises:
            MomentError: `NOT_ENOUGH_SPACE`.
        """
        seconds = source.duration_seconds or 0
        saved = self._tools.transcripts.get(TranscriptKey(video_key(source), quality, language))
        needed = _SPACE_MARGIN_BYTES + sum(download.size for download in downloads)
        if saved is None or not saved.is_complete:
            needed += int(seconds * _WAV_BYTES_PER_SECOND)
            if source.kind is SourceKind.LINK:
                needed += int(seconds * _DOWNLOAD_BYTES_PER_SECOND)
        self._folders.work.mkdir(parents=True, exist_ok=True)
        free = self._disk.free_bytes(self._folders.work)
        if free < needed:
            raise MomentError(MomentErrorCode.NOT_ENOUGH_SPACE, f"needed={needed};free={free}")


def clip_extras(
    settings: ClipSettings, style: ClipStyle, session: MomentSession | None, video: str, count: int
) -> list[tuple[str, ClipRange | None]]:
    """The hook line and cold open of each of `count` clips; empty for clips that are no moments."""
    extras: list[tuple[str, ClipRange | None]] = []
    if settings.split_mode is SplitMode.MOMENTS:
        found = {moment.id: moment for moment in picked_moments(session, video)}
        for moment_id in settings.moment_ids:
            moment = found.get(moment_id)
            hook, opening = "", None
            if moment is not None and style.uses_moment_hooks():
                hook = moment.hook
            if moment is not None and style.cold_open and moment.cold_open is not None:
                opening = ClipRange(moment.cold_open[0] / 1000, moment.cold_open[1] / 1000)
            extras.append((hook, opening))
    return (extras + [("", None)] * count)[:count]


def picked_moments(session: MomentSession | None, video: str) -> list[Moment]:
    """The ticked moments of a video's search, in the order they happen."""
    if session is None or video_key(session.source) != video:
        return []
    return sorted((m for m in session.moments if m.selected), key=lambda m: m.start_ms)
