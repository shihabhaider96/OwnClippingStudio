"""Edits caption lines without breaking their timing (port of `CaptionEditing.kt`).

A line keeps its start and end, and its words share that span.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from app.domain.captions import CaptionLine, CaptionWord

# The length of a line the person adds.
NEW_LINE_MS = 2_000


def edit_text(line: CaptionLine, new_text: str) -> CaptionLine | None:
    """Change the text of a line; `None` when the text is blank (the line is removed).

    With the same number of words every word keeps its own time. Otherwise the line's span is
    shared between the new words by their length.
    """
    parts = new_text.split()
    if not parts:
        return None
    if len(parts) == len(line.words):
        words = zip(line.words, parts, strict=True)
        return CaptionLine(tuple(replace(word, text=text) for word, text in words))
    return CaptionLine(_spread(parts, line.start_ms, line.end_ms))


def new_line(text: str, start_ms: int, clip_ms: int) -> CaptionLine | None:
    """A new two second line inside the clip; `None` for blank text or when there is no room."""
    parts = text.split()
    start = min(max(start_ms, 0), clip_ms)
    end = min(start + NEW_LINE_MS, clip_ms)
    if not parts or end <= start:
        return None
    return CaptionLine(_spread(parts, start, end))


def move_to(line: CaptionLine, new_start_ms: int, clip_ms: int) -> CaptionLine:
    """Move a line, keeping its length and the time of every word inside it, within the clip."""
    length = line.end_ms - line.start_ms
    shift = min(max(new_start_ms, 0), max(0, clip_ms - length)) - line.start_ms
    return CaptionLine(
        tuple(
            replace(word, start_ms=word.start_ms + shift, end_ms=word.end_ms + shift)
            for word in line.words
        )
    )


def apply_edit(
    lines: Sequence[CaptionLine], index: int | None, text: str, start_ms: int, clip_ms: int
) -> list[CaptionLine]:
    """One edit of the editor; the result is in time order.

    `index` is the line to change, or `None` to add a line. A blank text removes an existing line
    and adds nothing for a new one.
    """
    if index is None:
        added = new_line(text, start_ms, clip_ms)
        result = [*lines, added] if added else list(lines)
    elif not 0 <= index < len(lines):
        return list(lines)
    else:
        edited = edit_text(lines[index], text)
        moved = [move_to(edited, start_ms, clip_ms)] if edited else []
        result = [*lines[:index], *moved, *lines[index + 1 :]]
    return sorted(result, key=lambda line: line.start_ms)


def _spread(parts: list[str], start_ms: int, end_ms: int) -> tuple[CaptionWord, ...]:
    """Share a time span between words by their length; none overlap, the span is filled."""
    total = max(1, sum(len(part) for part in parts))
    span = end_ms - start_ms
    words: list[CaptionWord] = []
    cursor, used = start_ms, 0
    for index, text in enumerate(parts):
        used += len(text)
        end = end_ms if index == len(parts) - 1 else start_ms + span * used // total
        words.append(CaptionWord(text, cursor, end))
        cursor = end
    return tuple(words)
