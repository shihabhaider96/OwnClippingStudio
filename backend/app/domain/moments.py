"""Found moments: where they may start and end, which ones overlap, and which are worth showing.

Pure Python. A moment is a run of whole sentences, so it never starts or ends in the middle of one
and never cuts a word. All times are milliseconds from the start of the video.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from app.domain.captions import CaptionWord
from app.domain.sentences import Sentence

MIN_MOMENT_MS = 15_000
MAX_MOMENT_MS = 90_000
# A moment adjusted by hand may be a little longer or shorter than a found one.
MIN_ADJUSTED_MS = 3_000
MAX_ADJUSTED_MS = 180_000
# Silence kept before the first and after the last word, never reaching into a neighbouring word.
LEAD_IN_MS = 150
TAIL_MS = 300
# While a short moment is extended, a pause this long is only crossed when there is no other side,
_TOPIC_PAUSE_MS = 3_000
# and a pause this long never.
_SILENCE_PAUSE_MS = 8_000

# Candidates that share more than this part of the shorter one become one.
MERGE_OVERLAP = 0.5
# Two shown moments never share more than this part of the shorter one.
KEPT_OVERLAP = 0.2

# Weights of the combined score; the parts that are missing are left out and the rest re-weighted.
MODEL_WEIGHT = 0.6
SOUND_WEIGHT = 0.2
REPLAY_WEIGHT = 0.2
# What the list shows and pre-selects.
MIN_SHOWN_SCORE = 55
PRESELECT_SCORE = 70
MAX_SHOWN = 20
MAX_PRESELECTED = 10


class MomentCategory(StrEnum):
    """Why a moment is worth watching."""

    FUNNY = "funny"
    ANGRY = "angry"
    EMOTIONAL = "emotional"
    STORY = "story"
    OPINION = "opinion"
    TIP = "tip"
    SURPRISING = "surprising"


@dataclass(frozen=True, slots=True)
class Candidate:
    """A proposed moment: sentences `first` to `last` (inclusive) with the model's judgement."""

    first: int
    last: int
    category: MomentCategory
    score: int
    title: str
    hook: str
    # The most striking sentence, played first when "Cold open" is on.
    punch: int


@dataclass(frozen=True, slots=True)
class Moment:
    """One moment of the result list."""

    id: str
    first: int
    last: int
    start_ms: int
    end_ms: int
    category: MomentCategory
    score: int
    title: str
    hook: str
    first_words: str
    # The most striking sentence,
    punch: int = 0
    # and the line a cold open plays: `None` when the moment already starts with it.
    cold_open: tuple[int, int] | None = None
    selected: bool = False

    @property
    def length_ms(self) -> int:
        """How long the moment is."""
        return self.end_ms - self.start_ms


def span_ms(sentences: Sequence[Sentence], first: int, last: int) -> int:
    """Length of the speech from sentence `first` to sentence `last`."""
    return sentences[last].end_ms - sentences[first].start_ms


def _pause_after(sentences: Sequence[Sentence], index: int) -> int:
    """The silence between sentence `index` and the next one."""
    return sentences[index + 1].start_ms - sentences[index].end_ms


def _extend(sentences: Sequence[Sentence], first: int, last: int) -> tuple[int, int] | None:
    """Add neighbouring sentences until the moment is long enough; `None` when it cannot be.

    The side with the shorter pause is added first (it belongs to the same thought); on a tie the
    following sentence wins, because that is where the point of a story comes.
    """
    while span_ms(sentences, first, last) < MIN_MOMENT_MS:
        options: list[tuple[bool, int, int, tuple[int, int]]] = []
        if last + 1 < len(sentences):
            pause = _pause_after(sentences, last)
            options.append((pause > _TOPIC_PAUSE_MS, pause, 0, (first, last + 1)))
        if first > 0:
            pause = _pause_after(sentences, first - 1)
            options.append((pause > _TOPIC_PAUSE_MS, pause, 1, (first - 1, last)))
        usable = [
            option
            for option in options
            if option[1] <= _SILENCE_PAUSE_MS and span_ms(sentences, *option[3]) <= MAX_MOMENT_MS
        ]
        if not usable:
            return None
        first, last = min(usable)[3]
    return first, last


def _split(sentences: Sequence[Sentence], first: int, last: int) -> list[tuple[int, int]]:
    """Cut a moment that is too long at its longest pauses, keeping parts that are long enough."""
    if span_ms(sentences, first, last) <= MAX_MOMENT_MS:
        return [(first, last)]
    cuts = [
        index
        for index in range(first, last)
        if span_ms(sentences, first, index) >= MIN_MOMENT_MS
        and span_ms(sentences, index + 1, last) >= MIN_MOMENT_MS
    ]
    if not cuts:
        fitting = [i for i in range(first, last) if span_ms(sentences, first, i) <= MAX_MOMENT_MS]
        return [(first, fitting[-1])] if fitting else []
    middle = (sentences[first].start_ms + sentences[last].end_ms) / 2
    cut = max(cuts, key=lambda i: (_pause_after(sentences, i), -abs(sentences[i].end_ms - middle)))
    return _split(sentences, first, cut) + _split(sentences, cut + 1, last)


def fit_candidate(sentences: Sequence[Sentence], candidate: Candidate) -> list[Candidate]:
    """Give a candidate a usable length: extend a short one, split a long one.

    Each part keeps the judgement; its punch line is the model's when it lies inside the part.
    """
    first = max(0, min(candidate.first, len(sentences) - 1))
    last = max(first, min(candidate.last, len(sentences) - 1))
    fitted: list[Candidate] = []
    for part in _split(sentences, first, last):
        extended = _extend(sentences, *part)
        if extended is None or span_ms(sentences, *extended) < MIN_MOMENT_MS:
            continue
        start, end = extended
        punch = candidate.punch if start <= candidate.punch <= end else start
        fitted.append(replace(candidate, first=start, last=end, punch=punch))
    return fitted


def overlap_share(first: tuple[int, int], second: tuple[int, int]) -> float:
    """The shared time of two `(start, end)` spans as a part of the shorter one."""
    shared = min(first[1], second[1]) - max(first[0], second[0])
    shorter = min(first[1] - first[0], second[1] - second[0])
    return max(0, shared) / shorter if shorter > 0 else 0.0


def _times(sentences: Sequence[Sentence], candidate: Candidate) -> tuple[int, int]:
    """The speech span of a candidate."""
    return sentences[candidate.first].start_ms, sentences[candidate.last].end_ms


def merge_candidates(
    sentences: Sequence[Sentence], candidates: Sequence[Candidate]
) -> list[Candidate]:
    """Make one of candidates that mostly cover each other, best judgement first.

    Their union is used when it is still short enough; otherwise the better one stays as it is.
    """
    merged: list[Candidate] = []
    for candidate in sorted(candidates, key=lambda c: (-c.score, c.first)):
        times = _times(sentences, candidate)
        match = next(
            (
                number
                for number, kept in enumerate(merged)
                if overlap_share(_times(sentences, kept), times) > MERGE_OVERLAP
            ),
            None,
        )
        if match is None:
            merged.append(candidate)
            continue
        kept = merged[match]
        first, last = min(kept.first, candidate.first), max(kept.last, candidate.last)
        if span_ms(sentences, first, last) <= MAX_MOMENT_MS:
            merged[match] = replace(kept, first=first, last=last)
    return merged


def cut_times(
    words: Sequence[CaptionWord],
    sentences: Sequence[Sentence],
    first: int,
    last: int,
    duration_ms: int,
) -> tuple[int, int]:
    """Where to cut for sentences `first` to `last`: a little silence around them, no word cut."""
    opening, closing = sentences[first], sentences[last]
    before = words[opening.first_word - 1].end_ms if opening.first_word > 0 else 0
    after = (
        words[closing.last_word + 1].start_ms if closing.last_word + 1 < len(words) else duration_ms
    )
    start = min(opening.start_ms, max(before, opening.start_ms - LEAD_IN_MS))
    end = max(closing.end_ms, min(after, closing.end_ms + TAIL_MS))
    return max(0, start), min(duration_ms, end)


def combined_score(model: int, sound: float | None, replay: float | None) -> int:
    """The score a moment is ranked by, 0..100."""
    parts = [(float(model), MODEL_WEIGHT)]
    if sound is not None:
        parts.append((sound, SOUND_WEIGHT))
    if replay is not None:
        parts.append((replay, REPLAY_WEIGHT))
    total = sum(weight for _, weight in parts)
    return round(min(100.0, max(0.0, sum(value * weight for value, weight in parts) / total)))


def rank(moments: Sequence[Moment]) -> list[Moment]:
    """The list that is shown: strong enough, barely overlapping, best first, best pre-selected."""
    kept: list[Moment] = []
    for moment in sorted(moments, key=lambda m: (-m.score, m.start_ms)):
        if moment.score < MIN_SHOWN_SCORE or len(kept) == MAX_SHOWN:
            continue
        span = (moment.start_ms, moment.end_ms)
        if all(overlap_share(span, (o.start_ms, o.end_ms)) <= KEPT_OVERLAP for o in kept):
            kept.append(moment)
    return [
        replace(moment, selected=number < MAX_PRESELECTED and moment.score >= PRESELECT_SCORE)
        for number, moment in enumerate(kept)
    ]
