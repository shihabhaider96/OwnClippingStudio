"""Hiding offensive words in captions ("Hide bad words in captions"). Pure Python.

The words of the caption editor are never changed. Masking happens when captions are drawn or
written to a `.srt`: the first letter stays and the rest becomes stars (`f***`). A word can be
shown again per clip, which is remembered as its normalised spelling.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from app.domain.bad_word_lists import ALL
from app.domain.captions import CaptionLine, CaptionWord

_STAR = "*"
# Arabic vowel marks and the tatweel, and the Devanagari dot (nukta).
_IGNORED = re.compile(r"[\u064b-\u065f\u0670\u0640\u093c]")
# Arabic letters that Urdu writes with another code point, so that both spellings match.
_SAME_LETTER = str.maketrans(
    {"\u0643": "\u06a9", "\u064a": "\u06cc", "\u0649": "\u06cc", "\u0647": "\u06c1"}
)
# Leading and trailing characters that are not part of the word (quotes, commas, dashes).
_EDGES = re.compile(r"^([^\w]*)(.*?)([^\w]*)$", re.DOTALL)


@dataclass(frozen=True, slots=True)
class MaskedWord:
    """An offensive word found in a clip: its normalised spelling and how it is shown masked."""

    word: str
    shown: str


def normalise(word: str) -> str:
    """The spelling words are compared in: no case, no marks, one form per letter."""
    plain = unicodedata.normalize("NFC", word).casefold()
    return _IGNORED.sub("", plain).translate(_SAME_LETTER)


_BAD = frozenset(normalise(word) for word in ALL)


def _parts(text: str) -> tuple[str, str, str]:
    """The punctuation in front of a word, the word itself and the punctuation behind it."""
    match = _EDGES.match(text)
    assert match is not None
    return match.group(1), match.group(2), match.group(3)


def is_bad(text: str) -> bool:
    """True when the word (ignoring punctuation around it) is on the lists."""
    return normalise(_parts(text)[1]) in _BAD


def masked_form(core: str) -> str:
    """A word with its first letter kept and the others replaced by stars."""
    return core if len(core) < 2 else core[0] + _STAR * (len(core) - 1)


def mask_text(text: str, unmasked: Collection[str] = ()) -> str:
    """One word as it is drawn: masked when it is on the lists and not shown on purpose."""
    before, core, after = _parts(text)
    key = normalise(core)
    if key not in _BAD or key in unmasked:
        return text
    return before + masked_form(core) + after


def mask_lines(
    lines: Sequence[CaptionLine], unmasked: Collection[str] = ()
) -> tuple[CaptionLine, ...]:
    """The lines with every offensive word masked; times and all other words stay."""
    return tuple(
        CaptionLine(
            tuple(
                CaptionWord(mask_text(w.text, unmasked), w.start_ms, w.end_ms) for w in line.words
            )
        )
        for line in lines
    )


def masked_words(lines: Sequence[CaptionLine]) -> list[MaskedWord]:
    """The distinct offensive words of some lines, in order, for the editor to list.

    Words the person chose to show are listed too, so the choice can be undone.
    """
    found: dict[str, MaskedWord] = {}
    for line in lines:
        for word in line.words:
            _, core, _ = _parts(word.text)
            key = normalise(core)
            if key in _BAD and key not in found:
                found[key] = MaskedWord(key, masked_form(core))
    return list(found.values())
