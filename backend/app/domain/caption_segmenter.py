"""Splits words into caption lines and the groups a style shows (port of `CaptionSegmenter.kt`)."""

from __future__ import annotations

from collections.abc import Sequence

from app.domain.caption_settings import CaptionTemplate
from app.domain.captions import CaptionLine, CaptionWord

# A line holds at most this many characters (two rows of about 21 when drawn).
MAX_LINE_CHARS = 42
# A pause longer than this starts a new line.
MAX_GAP_MS = 700
# A line is never longer than this, so a caption does not stay too long.
MAX_LINE_MS = 5_000
# The "bold pop" style shows at most this many words at a time.
POP_MAX_WORDS = 3
# Ends of sentences, including the Urdu, Arabic and Hindi full stops and question marks.
_SENTENCE_MARKS = (".", "!", "?", "\u06d4", "\u061f", "\u0964")


def segment(words: Sequence[CaptionWord]) -> list[CaptionLine]:
    """Group words (in time order) into lines.

    A new line starts after a pause, when the line would get too long in characters or in time, or
    after a word that ends a sentence. Blank words are dropped.
    """
    lines: list[CaptionLine] = []
    current: list[CaptionWord] = []
    for word in words:
        if not word.text.strip():
            continue
        if current and _starts_new_line(current, word):
            lines.append(CaptionLine(tuple(current)))
            current = []
        current.append(word)
    if current:
        lines.append(CaptionLine(tuple(current)))
    return lines


def _starts_new_line(current: list[CaptionWord], word: CaptionWord) -> bool:
    """Whether `word` must start a new line after the words in `current`."""
    chars = sum(len(item.text) + 1 for item in current) + len(word.text)
    return (
        word.start_ms - current[-1].end_ms > MAX_GAP_MS
        or chars > MAX_LINE_CHARS
        or word.end_ms - current[0].start_ms > MAX_LINE_MS
        or current[-1].text.endswith(_SENTENCE_MARKS)
    )


def display_groups(lines: Sequence[CaptionLine], template: CaptionTemplate) -> list[CaptionLine]:
    """What a style shows: "bold pop" one to three words at a time, every other style the lines."""
    if template is not CaptionTemplate.BOLD_POP:
        return list(lines)
    return [
        CaptionLine(line.words[start : start + POP_MAX_WORDS])
        for line in lines
        for start in range(0, len(line.words), POP_MAX_WORDS)
    ]


def group_at(groups: Sequence[CaptionLine], time_ms: int) -> CaptionLine | None:
    """The group on screen at a time, or `None` between groups."""
    return next(
        (group for group in reversed(groups) if group.start_ms <= time_ms < group.end_ms), None
    )


def current_word_index(line: CaptionLine, time_ms: int) -> int:
    """The index of the last word that has started, or 0 before the first."""
    started = [index for index, word in enumerate(line.words) if time_ms >= word.start_ms]
    return started[-1] if started else 0
