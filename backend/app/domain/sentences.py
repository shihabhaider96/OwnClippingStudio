"""A transcript as sentences: the smallest pieces a moment can start or end with. Pure Python.

All times are milliseconds from the start of the video.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.captions import CaptionWord

# A pause longer than this ends a sentence even without punctuation.
SENTENCE_PAUSE_MS = 800
# Speech without punctuation or long pauses is still cut: after this long at the next small pause,
LONG_SENTENCE_MS = 14_000
SMALL_PAUSE_MS = 150
# and after this many words in any case.
MAX_SENTENCE_WORDS = 45
# Ends of sentences, including the Urdu, Arabic and Hindi full stops and question marks.
_ENDERS = (".", "!", "?", "\u2026", "\u06d4", "\u061f", "\u0964")
_CLOSERS = "\"')]\u201d\u2019"


@dataclass(frozen=True, slots=True)
class Sentence:
    """Words that belong together; `first_word` and `last_word` index the transcript's words."""

    index: int
    start_ms: int
    end_ms: int
    text: str
    first_word: int
    last_word: int


def tidy_words(words: Sequence[CaptionWord]) -> list[CaptionWord]:
    """Transcribed words made safe to use: trimmed, in time order and never overlapping."""
    tidy: list[CaptionWord] = []
    previous_end = 0
    for word in words:
        text = " ".join(word.text.split())
        if not text:
            continue
        start = max(word.start_ms, previous_end)
        end = max(word.end_ms, start + 1)
        tidy.append(CaptionWord(text, start, end))
        previous_end = end
    return tidy


def _ends_sentence(words: Sequence[CaptionWord], index: int, first: int) -> bool:
    """True when a sentence that began at word `first` ends with word `index`."""
    if index + 1 == len(words):
        return True
    word = words[index]
    pause = words[index + 1].start_ms - word.end_ms
    return (
        word.text.rstrip(_CLOSERS).endswith(_ENDERS)
        or pause > SENTENCE_PAUSE_MS
        or (word.end_ms - words[first].start_ms > LONG_SENTENCE_MS and pause > SMALL_PAUSE_MS)
        or index - first + 1 >= MAX_SENTENCE_WORDS
    )


def split_sentences(words: Sequence[CaptionWord]) -> list[Sentence]:
    """Group tidy words (see `tidy_words`) into sentences."""
    sentences: list[Sentence] = []
    first = 0
    for index in range(len(words)):
        if not _ends_sentence(words, index, first):
            continue
        text = " ".join(word.text for word in words[first : index + 1])
        sentences.append(
            Sentence(len(sentences), words[first].start_ms, words[index].end_ms, text, first, index)
        )
        first = index + 1
    return sentences
