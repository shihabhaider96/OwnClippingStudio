"""What the sound and the viewers say about a moment, and which language is spoken. Pure Python.

The sound score uses loudness, speech rate and reactions (laughter, shouting, applause, crying).
The replay score uses YouTube's "Most replayed" data. Both are 0..100 where an ordinary part of
the video is about 60, so they lift or lower the model's judgement without drowning it.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean, pstdev

from app.domain.captions import CaptionWord

# The sound score of an ordinary moment, and what the parts add or take away.
_ORDINARY = 60.0
_PER_LOUDNESS_DEVIATION = 12.0
_PER_RATE_DEVIATION = 8.0
_FOR_REACTION = 30.0
# The loudest part of a moment: this share of its seconds.
_PEAK_SHARE = 0.2
# The start of a video is "replayed" simply because everybody starts there.
_IGNORED_OPENING_SHARE = 0.02

# Language samples: this long, taken at these places of the video.
LANGUAGE_SAMPLE_SECONDS = 30
_LANGUAGE_PLACES = (0.1, 0.3, 0.5, 0.7, 0.9)
_SHORT_VIDEO_SECONDS = 150
# Spoken Urdu and Hindi sound alike; detection often swaps them.
_TWINS = ("ur", "hi")


@dataclass(frozen=True, slots=True)
class SoundSecond:
    """One second of the video: how loud it is (dB) and how strong a reaction is heard (0..1)."""

    loudness: float
    reaction: float = 0.0


@dataclass(frozen=True, slots=True)
class ReplaySegment:
    """A part of the video and how much it is replayed (0..1)."""

    start: float
    end: float
    value: float


def _peak(levels: Sequence[float]) -> float:
    """The average of the loudest seconds."""
    count = max(1, round(len(levels) * _PEAK_SHARE))
    return fmean(sorted(levels, reverse=True)[:count])


class SoundProfile:
    """The sound of a whole video, prepared so single moments can be compared with it."""

    def __init__(self, seconds: Sequence[SoundSecond], words: Sequence[CaptionWord]) -> None:
        """Measure what is ordinary in this video."""
        self._seconds = tuple(seconds)
        self._word_starts = [word.start_ms for word in words]
        levels = [second.loudness for second in self._seconds]
        self._ordinary_peak = _peak(levels) if levels else 0.0
        self._spread = max(pstdev(levels), 1.0) if levels else 1.0
        length_s = max(len(self._seconds), 1)
        self._rate = len(self._word_starts) / length_s
        self._rate_spread = max(self._rate * 0.3, 0.1)

    def score(self, start_ms: int, end_ms: int) -> float | None:
        """The sound score of a span, or `None` without sound measurements."""
        part = self._seconds[start_ms // 1000 : max(start_ms // 1000 + 1, end_ms // 1000)]
        if not part:
            return None
        loud = (_peak([s.loudness for s in part]) - self._ordinary_peak) / self._spread
        words = bisect_left(self._word_starts, end_ms) - bisect_left(self._word_starts, start_ms)
        pace = (words / max((end_ms - start_ms) / 1000, 1.0) - self._rate) / self._rate_spread
        reaction = max(s.reaction for s in part)
        value = (
            _ORDINARY
            + _PER_LOUDNESS_DEVIATION * max(-2.0, min(2.0, loud))
            + _PER_RATE_DEVIATION * max(-2.0, min(2.0, pace))
            + _FOR_REACTION * reaction
        )
        return max(0.0, min(100.0, value))


def quietest_cut(levels: Sequence[float], target: int, radius: int) -> int:
    """The quietest place within `radius` of `target` (indexes of `levels`).

    Long recordings are transcribed in pieces; cutting where it is quiet keeps words whole.
    """
    low, high = max(0, target - radius), min(len(levels), target + radius + 1)
    if low >= high:
        return min(max(target, 0), len(levels))
    return min(range(low, high), key=lambda i: (levels[i], abs(i - target)))


def parse_replays(data: object) -> list[ReplaySegment]:
    """YouTube's "Most replayed" segments from yt-dlp's `heatmap`; anything unusable is left out."""
    if not isinstance(data, list):
        return []
    segments: list[ReplaySegment] = []
    for entry in data:
        if not isinstance(entry, Mapping):
            continue
        values = [entry.get(key) for key in ("start_time", "end_time", "value")]
        if not all(isinstance(v, int | float) and not isinstance(v, bool) for v in values):
            continue
        start, end, value = (float(v) for v in values if isinstance(v, int | float))
        if 0 <= start < end and 0 <= value <= 1:
            segments.append(ReplaySegment(start, end, value))
    return sorted(segments, key=lambda s: s.start)


def replay_score(
    segments: Sequence[ReplaySegment], start_ms: int, end_ms: int, duration: float
) -> float | None:
    """How replayed a span is compared with the rest of the video (20..100), or `None`.

    The opening of the video is left out: its replays say nothing about its content.
    """
    usable = [s for s in segments if s.start >= duration * _IGNORED_OPENING_SHARE]
    start, end = start_ms / 1000, end_ms / 1000
    overlapping = [(min(end, s.end) - max(start, s.start), s.value) for s in usable]
    overlapping = [(shared, value) for shared, value in overlapping if shared > 0]
    if not overlapping:
        return None
    mean = sum(shared * value for shared, value in overlapping) / sum(s for s, _ in overlapping)
    below = sum(s.value < mean for s in usable) + sum(s.value == mean for s in usable) / 2
    return 20.0 + 80.0 * below / len(usable)


def language_sample_offsets(duration: float) -> list[float]:
    """Where to listen to guess the language: five places spread over the video.

    One guess from the opening is not enough: music or an intro in another language misleads it.
    """
    if duration <= _SHORT_VIDEO_SECONDS:
        return [0.0]
    return [
        round(min(duration * place, duration - LANGUAGE_SAMPLE_SECONDS), 1)
        for place in _LANGUAGE_PLACES
    ]


def vote_language(samples: Sequence[Mapping[str, float]]) -> str | None:
    """The language the samples agree on (probabilities added up), or `None` without any.

    Urdu and Hindi are counted together against other languages, then the likelier one wins.
    """
    totals: dict[str, float] = {}
    for sample in samples:
        for code, probability in sample.items():
            totals[code] = totals.get(code, 0.0) + probability
    if not totals:
        return None
    together = sum(totals.get(code, 0.0) for code in _TWINS)
    other = max((code for code in totals if code not in _TWINS), key=totals.__getitem__, default="")
    if together > totals.get(other, 0.0):
        return max(_TWINS, key=lambda code: totals.get(code, 0.0))
    return other
