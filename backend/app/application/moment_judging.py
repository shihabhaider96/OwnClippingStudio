"""Second half of a search: the local model reads the transcript and the results are ranked.

Two passes. The first reads overlapping windows and proposes moments. Their boundaries are then
fixed by the app's own rules, and the best ones are shown to the model again, one at a time with
their surroundings, to check that each makes sense on its own. Progress is saved after every
answer. An answer that is not usable is asked for once more and otherwise skipped.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from app.application.job_ports import CancelToken
from app.application.moment_ports import ModelSession
from app.domain.captions import CaptionWord
from app.domain.cold_open import cold_open_range
from app.domain.moment_job import MomentSession, MomentStage, SearchWork, Transcript
from app.domain.moment_prompt import (
    NOT_SELF_CONTAINED_PENALTY,
    REVIEW_SCHEMA,
    REVIEW_SYSTEM,
    SEARCH_SCHEMA,
    SEARCH_SYSTEM,
    InvalidAnswerError,
    Review,
    parse_review,
    parse_search,
    review_prompt,
    review_range,
    search_prompt,
    windows,
)
from app.domain.moment_signals import SoundProfile, replay_score
from app.domain.moments import (
    Candidate,
    Moment,
    combined_score,
    cut_times,
    fit_candidate,
    merge_candidates,
    rank,
)
from app.domain.sentences import Sentence, split_sentences
from app.domain.template_catalog import MAX_TEXT_LENGTH

logger = logging.getLogger(__name__)

# How many candidates are checked a second time: this many per hour of video, within limits.
_REVIEWS_PER_HOUR = 30
_MIN_REVIEWS = 30
_MAX_REVIEWS = 60
_FIRST_WORDS = 12

# Saves the work so far (raising `Cancelled` when the search was stopped).
Save = Callable[[SearchWork], None]
StageReport = Callable[[MomentStage, float], None]


def short_hook(hook: str) -> str:
    """The hook line cut at a word so that it fits the "Hook text" template."""
    if len(hook) <= MAX_TEXT_LENGTH:
        return hook
    cut = hook[: MAX_TEXT_LENGTH + 1].rsplit(" ", 1)[0]
    return cut[:MAX_TEXT_LENGTH].rstrip(" ,;:-")


def first_words(words: Sequence[CaptionWord], sentence: Sentence) -> str:
    """The opening words of a moment, for its card."""
    opening = words[sentence.first_word : sentence.first_word + _FIRST_WORDS]
    return " ".join(word.text for word in opening)


@dataclass(frozen=True, slots=True)
class Material:
    """Everything known about the video that candidates are judged with."""

    words: tuple[CaptionWord, ...]
    sentences: tuple[Sentence, ...]
    sound: SoundProfile
    work: SearchWork
    duration: float

    @classmethod
    def of(cls, session: MomentSession, transcript: Transcript) -> Material:
        """Prepare the material of a search."""
        return cls(
            transcript.words,
            tuple(split_sentences(transcript.words)),
            SoundProfile(transcript.sound, transcript.words),
            session.work,
            float(session.source.duration_seconds or 0),
        )

    def score(self, candidate: Candidate) -> int:
        """The combined score of a candidate."""
        start = self.sentences[candidate.first].start_ms
        end = self.sentences[candidate.last].end_ms
        return combined_score(
            candidate.score,
            self.sound.score(start, end),
            replay_score(self.work.replays or (), start, end, self.duration),
        )

    def moment(self, candidate: Candidate) -> Moment:
        """A candidate with cut times, its combined score and its cold open."""
        start, end = cut_times(
            self.words,
            self.sentences,
            candidate.first,
            candidate.last,
            round(self.duration * 1000),
        )
        punch = self.sentences[candidate.punch].first_word
        return Moment(
            id=uuid.uuid4().hex[:12],
            first=candidate.first,
            last=candidate.last,
            start_ms=start,
            end_ms=end,
            category=candidate.category,
            score=self.score(candidate),
            title=candidate.title,
            hook=short_hook(candidate.hook),
            first_words=first_words(self.words, self.sentences[candidate.first]),
            punch=candidate.punch,
            cold_open=cold_open_range(self.words, punch, (start, end)),
        )


def _ask[Answer](
    model: ModelSession,
    system: str,
    user: str,
    schema: dict[str, object],
    parse: Callable[[str], Answer],
    cancel: CancelToken,
) -> Answer | None:
    """Ask, and once more when the answer cannot be used; `None` when both cannot."""
    for again in (False, True):
        answer = model.ask(system, user, schema, cancel, again=again)
        try:
            return parse(answer)
        except InvalidAnswerError:
            logger.warning("Unusable model answer%s: %.200s", " again" if again else "", answer)
    return None


def read_windows(
    model: ModelSession,
    material: Material,
    work: SearchWork,
    save: Save,
    report: StageReport,
    cancel: CancelToken,
) -> SearchWork:
    """First pass: collect candidates window by window."""
    spans = windows(material.sentences)
    for number in range(work.windows_done, len(spans)):
        report(MomentStage.FINDING, number / len(spans))
        span = spans[number]
        found = _ask(
            model,
            SEARCH_SYSTEM,
            search_prompt(material.sentences, span),
            SEARCH_SCHEMA,
            lambda answer, span=span: parse_search(answer, span),  # type: ignore[misc]
            cancel,
        )
        work = replace(work, windows_done=number + 1, candidates=(*work.candidates, *(found or ())))
        save(work)
    report(MomentStage.FINDING, 1.0)
    return work


def choose_for_review(material: Material, candidates: Sequence[Candidate]) -> tuple[Candidate, ...]:
    """Give candidates usable boundaries, merge the overlapping ones and keep the best."""
    fitted = [part for c in candidates for part in fit_candidate(material.sentences, c)]
    merged = merge_candidates(material.sentences, fitted)
    hours = material.duration / 3600
    limit = min(_MAX_REVIEWS, max(_MIN_REVIEWS, round(hours * _REVIEWS_PER_HOUR)))
    return tuple(sorted(merged, key=material.score, reverse=True)[:limit])


def _checked(material: Material, original: Candidate, review: Review | None) -> Moment | None:
    """The moment a reviewed candidate becomes; `None` when nothing usable is left.

    Without a usable second answer the first judgement stays.
    """
    candidate = original
    if review is not None:
        candidate = review.candidate
        if not review.self_contained:
            penalised = max(0, candidate.score - NOT_SELF_CONTAINED_PENALTY)
            candidate = replace(candidate, score=penalised)
    parts = fit_candidate(material.sentences, candidate)
    if not parts:
        return None
    best = next((p for p in parts if p.first <= candidate.punch <= p.last), parts[0])
    return material.moment(best)


def review_candidates(
    model: ModelSession,
    material: Material,
    work: SearchWork,
    save: Save,
    report: StageReport,
    cancel: CancelToken,
) -> SearchWork:
    """Second pass: check every chosen candidate on its own."""
    chosen = work.to_review or ()
    for number in range(work.reviewed, len(chosen)):
        report(MomentStage.CHECKING, number / len(chosen))
        candidate = chosen[number]
        shown = review_range(material.sentences, candidate)
        review = _ask(
            model,
            REVIEW_SYSTEM,
            review_prompt(material.sentences, candidate),
            REVIEW_SCHEMA,
            lambda answer, shown=shown, first=candidate.score: parse_review(  # type: ignore[misc]
                answer, shown, first
            ),
            cancel,
        )
        moment = _checked(material, candidate, review)
        checked = work.checked if moment is None else (*work.checked, moment)
        work = replace(work, reviewed=number + 1, checked=checked)
        save(work)
    report(MomentStage.CHECKING, 1.0)
    return work


def result(work: SearchWork, *, show_more: bool = False) -> tuple[Moment, ...]:
    """The shown list of a finished search."""
    return tuple(rank(work.checked, show_more=show_more))
