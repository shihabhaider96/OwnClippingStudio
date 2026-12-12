"""What the local language model is asked, and how its answers are read. Pure Python.

The model must answer with strict JSON (the runtime also forces the shape). An answer that cannot
be read raises `InvalidAnswerError`, so it can be asked again or skipped; single entries that make
no sense are dropped. The model never decides times: it names sentences by their number.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.moments import Candidate, MomentCategory
from app.domain.sentences import Sentence

# Raise it when the prompts or the scoring change: kept results of older versions are not reused.
PROMPT_VERSION = 2

# One reading of the transcript: about five minutes of speech, overlapping by a minute.
WINDOW_MS = 300_000
OVERLAP_MS = 60_000
# Urdu and Hindi need more tokens per letter; this keeps a window inside the model's memory.
MAX_WINDOW_CHARS = 5_000
MAX_PER_WINDOW = 5
# Sentences shown around a candidate when it is checked again.
REVIEW_CONTEXT = 2
# A candidate that does not make sense on its own loses this much.
NOT_SELF_CONTAINED_PENALTY = 10
# The second check moves the first score by at most this much, up or down, so that both passes
# stay on one scale.
MAX_SCORE_CHANGE = 30
MAX_TITLE_CHARS = 80
MAX_SUMMARY_CHARS = 160
# Room for the model to finish its line; it is asked for less (the "Hook text" template's limit).
MAX_HOOK_CHARS = 60

_CATEGORIES = [category.value for category in MomentCategory]
_TEXT_RULE = "Write title and hook in the same language and script as the transcript."
_LANGUAGE_RULE = (
    "The transcript can be in any language (for example Urdu, Hindi, Arabic or English) or a mix "
    "of them. Read and judge it in the language it is written in; mixing languages is normal and "
    "is not a fault."
)

SEARCH_SYSTEM = f"""You pick moments from a video transcript that work as a short clip on their own.
{_LANGUAGE_RULE}
Each line is: [sentence number] (time) text.
A good moment makes sense without anything before it, is complete from its first to its last \
sentence, lasts 15 to 90 seconds, and is funny, angry, emotional, a story, a strong opinion, a \
useful tip or a surprising fact.
For each moment give: start and end (sentence numbers, inclusive), category, score 0-100 (how \
likely a viewer watches it to the end; most talk is below 50, but a calm talk, a lesson or advice \
with one clear and useful idea can score 70 or more), title, hook (at most 6 words and 40 \
characters that make people watch, without inventing anything) and punch (the number of the \
single most striking sentence inside the moment). {_TEXT_RULE}
Skip greetings, adverts and small talk. Return at most {MAX_PER_WINDOW} moments; return an empty \
list if nothing is good. Answer with JSON only."""

REVIEW_SYSTEM = f"""You check one proposed short clip from a video transcript.
{_LANGUAGE_RULE}
Each line is: [sentence number] (time) text. The proposed clip is between the marks CLIP START \
and CLIP END; the other lines are what surrounds it. A first reading already gave the clip a score \
out of 100.
Answer in this order:
summary: one short sentence about what the clip says, in the language of the transcript.
start, end: the sentence numbers the clip should really have, so that it begins with the beginning \
of the thought and ends when it is finished.
self_contained: true when someone who saw nothing else can follow it. Be fair: a clip that \
explains one idea from its start is self contained, also in a calm talk. False only when it \
depends on something said before, such as "as I said" or a missing subject.
change: a whole number from -{MAX_SCORE_CHANGE} to {MAX_SCORE_CHANGE}: how much better (+) or \
worse (-) the clip is than that first score, now that the surroundings are visible. Use 0 when the \
first score still fits. Do not lower it only because the speaker is calm.
category, title, hook (at most 6 words and 40 characters that make people watch, without \
inventing anything) and punch (the number of the most striking sentence inside the clip).
{_TEXT_RULE}
Answer with JSON only."""


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    """A JSON schema object with every property required and no others."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_FIELDS: dict[str, Any] = {
    "start": {"type": "integer"},
    "end": {"type": "integer"},
    "category": {"type": "string", "enum": _CATEGORIES},
    "score": {"type": "integer", "minimum": 0, "maximum": 100},
    "title": {"type": "string", "maxLength": MAX_TITLE_CHARS},
    "hook": {"type": "string", "maxLength": MAX_HOOK_CHARS},
    "punch": {"type": "integer"},
}
SEARCH_SCHEMA = _object(
    {"moments": {"type": "array", "maxItems": MAX_PER_WINDOW, "items": _object(_FIELDS)}}
)
_REVIEW_FIELDS: dict[str, Any] = {
    "summary": {"type": "string", "maxLength": MAX_SUMMARY_CHARS},
    "start": _FIELDS["start"],
    "end": _FIELDS["end"],
    "self_contained": {"type": "boolean"},
    "change": {"type": "integer", "minimum": -MAX_SCORE_CHANGE, "maximum": MAX_SCORE_CHANGE},
    "category": _FIELDS["category"],
    "title": _FIELDS["title"],
    "hook": _FIELDS["hook"],
    "punch": _FIELDS["punch"],
}
REVIEW_SCHEMA = _object(_REVIEW_FIELDS)


class InvalidAnswerError(Exception):
    """The model's answer is not the JSON that was asked for."""


@dataclass(frozen=True, slots=True)
class Review:
    """The second look at a candidate."""

    candidate: Candidate
    self_contained: bool


def windows(sentences: Sequence[Sentence]) -> list[tuple[int, int]]:
    """Overlapping `(first, last)` sentence ranges that together cover the transcript."""
    found: list[tuple[int, int]] = []
    first = 0
    while first < len(sentences):
        last, chars = first, len(sentences[first].text)
        while (
            last + 1 < len(sentences)
            and sentences[last + 1].end_ms - sentences[first].start_ms <= WINDOW_MS
            and chars + len(sentences[last + 1].text) <= MAX_WINDOW_CHARS
        ):
            last += 1
            chars += len(sentences[last].text)
        found.append((first, last))
        if last + 1 == len(sentences):
            break
        resume_at = sentences[last].end_ms - OVERLAP_MS
        first = next(
            (i for i in range(first + 1, last + 1) if sentences[i].start_ms >= resume_at), last + 1
        )
    return found


def _line(sentence: Sentence) -> str:
    """One sentence as the model reads it."""
    seconds = sentence.start_ms // 1000
    return f"[{sentence.index}] ({seconds // 60}:{seconds % 60:02d}) {sentence.text}"


def search_prompt(sentences: Sequence[Sentence], window: tuple[int, int]) -> str:
    """The transcript of one window."""
    return "\n".join(_line(sentence) for sentence in sentences[window[0] : window[1] + 1])


def review_range(sentences: Sequence[Sentence], candidate: Candidate) -> tuple[int, int]:
    """The sentences shown when a candidate is checked again."""
    return (
        max(0, candidate.first - REVIEW_CONTEXT),
        min(len(sentences) - 1, candidate.last + REVIEW_CONTEXT),
    )


def review_prompt(sentences: Sequence[Sentence], candidate: Candidate) -> str:
    """A candidate with its surroundings."""
    low, high = review_range(sentences, candidate)
    lines: list[str] = [f"First score: {candidate.score}"]
    for index in range(low, high + 1):
        if index == candidate.first:
            lines.append("CLIP START")
        lines.append(_line(sentences[index]))
        if index == candidate.last:
            lines.append("CLIP END")
    return "\n".join(lines)


def _load(answer: str) -> dict[str, Any]:
    """The answer as a JSON object.

    Raises:
        InvalidAnswerError: when it is anything else.
    """
    try:
        data = json.loads(answer)
    except (ValueError, RecursionError) as error:
        raise InvalidAnswerError(answer[:200]) from error
    if not isinstance(data, dict):
        raise InvalidAnswerError(answer[:200])
    return data


def _whole(value: object) -> int | None:
    """A whole number, or `None` (booleans do not count)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _short(value: object, limit: int) -> str:
    """One line of text of at most `limit` characters; empty when it is not text."""
    return " ".join(value.split())[:limit].strip() if isinstance(value, str) else ""


def _candidate(data: object, shown: tuple[int, int]) -> Candidate | None:
    """One entry of an answer, or `None` when it does not fit the sentences that were shown."""
    if not isinstance(data, dict):
        return None
    start, end = _whole(data.get("start")), _whole(data.get("end"))
    score, punch = _whole(data.get("score")), _whole(data.get("punch"))
    category, title = data.get("category"), _short(data.get("title"), MAX_TITLE_CHARS)
    if start is None or end is None or score is None or category not in _CATEGORIES or not title:
        return None
    if not shown[0] <= start <= end <= shown[1]:
        return None
    if punch is None or not start <= punch <= end:
        punch = start
    hook = _short(data.get("hook"), MAX_HOOK_CHARS) or title
    return Candidate(
        start, end, MomentCategory(str(category)), min(100, max(0, score)), title, hook, punch
    )


def parse_search(answer: str, window: tuple[int, int]) -> list[Candidate]:
    """The candidates of one window.

    Raises:
        InvalidAnswerError: when the answer is not `{"moments": [...]}`.
    """
    entries = _load(answer).get("moments")
    if not isinstance(entries, list):
        raise InvalidAnswerError(answer[:200])
    found = (_candidate(entry, window) for entry in entries[:MAX_PER_WINDOW])
    return [candidate for candidate in found if candidate is not None]


def parse_review(answer: str, shown: tuple[int, int], first_score: int) -> Review:
    """The second look at one candidate; its score is the first score moved by `change`.

    Raises:
        InvalidAnswerError: when the answer cannot be used.
    """
    data = _load(answer)
    change = _whole(data.get("change"))
    if change is None or not isinstance(data.get("self_contained"), bool):
        raise InvalidAnswerError(answer[:200])
    moved = first_score + min(MAX_SCORE_CHANGE, max(-MAX_SCORE_CHANGE, change))
    candidate = _candidate({**data, "score": moved}, shown)
    if candidate is None:
        raise InvalidAnswerError(answer[:200])
    return Review(candidate, data["self_contained"])
