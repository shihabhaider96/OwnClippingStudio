"""Which writing system a text uses, and what that means for drawing it. Pure Python.

The template fonts only have Latin letters, so Urdu (Arabic script) and Hindi (Devanagari) text
gets a font of its own. Both of those fonts also have Latin letters, for mixed texts.
"""

from __future__ import annotations

import unicodedata
from enum import StrEnum
from itertools import groupby

_ARABIC_RANGES = (
    (0x0600, 0x06FF),
    (0x0750, 0x077F),
    (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF),
    (0xFE70, 0xFEFF),
)
_DEVANAGARI_RANGES = ((0x0900, 0x097F), (0xA8E0, 0xA8FF))
# Characters that join the letter before them to the next one.
_VIRAMA = "्"
_ZERO_WIDTH_JOINERS = ("‌", "‍")
# Right-to-left embedding and its end (Unicode bidirectional controls, invisible).
_RTL_EMBEDDING = "‫"
_END_EMBEDDING = "‬"


class Script(StrEnum):
    """The writing systems the bundled fonts cover."""

    LATIN = "latin"
    ARABIC = "arabic"
    DEVANAGARI = "devanagari"


def char_script(char: str) -> Script | None:
    """The script of a character; `None` for spaces, digits, punctuation and other shared ones."""
    code = ord(char)
    # Digits and punctuation inside the blocks belong to the script that uses them.
    for script, ranges in (
        (Script.ARABIC, _ARABIC_RANGES),
        (Script.DEVANAGARI, _DEVANAGARI_RANGES),
    ):
        if any(low <= code <= high for low, high in ranges):
            return script
    return (
        Script.LATIN if char.isalpha() and unicodedata.name(char, "").startswith("LATIN") else None
    )


def dominant_script(text: str) -> Script:
    """The script whose font draws `text`: Urdu or Hindi as soon as any of it is there.

    A text with both uses the one with more characters.
    """
    scripts = [char_script(char) for char in text]
    arabic, devanagari = scripts.count(Script.ARABIC), scripts.count(Script.DEVANAGARI)
    if arabic == 0 and devanagari == 0:
        return Script.LATIN
    return Script.ARABIC if arabic >= devanagari else Script.DEVANAGARI


def is_right_to_left(text: str) -> bool:
    """The direction of a paragraph: that of its first letter (the Unicode rule)."""
    for char in text:
        direction = unicodedata.bidirectional(char)
        if direction in ("L", "R", "AL"):
            return direction != "L"
    return False


def embed_right_to_left(line: str) -> str:
    """Mark a line as part of a right-to-left paragraph.

    FFmpeg's `drawtext` always orders a line left to right; inside an embedding the words, numbers
    and punctuation of an Urdu line come out in the right order.
    """
    return f"{_RTL_EMBEDDING}{line}{_END_EMBEDDING}"


def script_runs(text: str) -> tuple[tuple[Script, str], ...]:
    """Cut `text` where the script changes; shared characters stay with the letters before them."""
    current = next((s for s in map(char_script, text) if s is not None), Script.LATIN)
    tagged: list[tuple[Script, str]] = []
    for char in text:
        current = char_script(char) or current
        tagged.append((current, char))
    return tuple(
        (script, "".join(char for _, char in group))
        for script, group in groupby(tagged, key=lambda pair: pair[0])
    )


def drawing_pieces(line: str) -> tuple[str, ...]:
    """The pieces of a line that must be drawn one by one.

    FFmpeg shapes a whole line by the script of its first letter. A Hindi line that starts with a
    Latin word would get no Devanagari shaping (broken vowel signs), so that start is split off.
    """
    runs = script_runs(line)
    if runs and runs[0][0] is Script.LATIN:
        start = 0
        for script, text in runs:
            if script is Script.DEVANAGARI:
                return line[:start], line[start:]
            start += len(text)
    return (line,)


def can_split(word: str, index: int) -> bool:
    """True when a long word may be broken before `word[index]` without tearing a letter apart."""
    before, after = word[index - 1], word[index]
    return not (
        unicodedata.category(after).startswith("M")
        or after in _ZERO_WIDTH_JOINERS
        or before in (_VIRAMA, *_ZERO_WIDTH_JOINERS)
    )
