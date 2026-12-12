"""Hiding offensive words in captions: the word match, the mask and what is shown on purpose."""

import pytest

from app.domain.bad_words import (
    is_bad,
    mask_lines,
    mask_text,
    masked_form,
    masked_words,
    normalise,
)
from app.domain.captions import CaptionLine, CaptionWord


def line(*texts: str) -> CaptionLine:
    """A line whose words follow each other."""
    return CaptionLine(
        tuple(CaptionWord(text, i * 100, i * 100 + 90) for i, text in enumerate(texts))
    )


@pytest.mark.parametrize(
    ("word", "masked"),
    [
        ("fuck", "f***"),
        ("Fucking", "F******"),
        ("shit,", "s***,"),
        ('"bullshit!"', '"b*******!"'),
        ("NIGGAS", "N*****"),
        ("حرامی", "ح****"),
        ("मादरचोद", "म******"),
        ("chutiya", "c******"),
    ],
)
def test_offensive_words_keep_their_first_letter_in_english_urdu_and_hindi(
    word: str, masked: str
) -> None:
    assert mask_text(word) == masked


@pytest.mark.parametrize("word", ["hello", "class", "assistant", "حرام", "ہم", "नमस्ते", "", "..."])
def test_other_words_are_left_alone(word: str) -> None:
    assert mask_text(word) == word
    assert not is_bad(word)


def test_spelling_variants_of_urdu_letters_and_marks_still_match() -> None:
    assert is_bad("حَرامي")  # Arabic yeh and vowel marks
    assert is_bad("حرامی")
    assert normalise("Fuck") == "fuck"


def test_a_word_shown_on_purpose_is_not_masked() -> None:
    assert mask_text("fuck", {"fuck"}) == "fuck"
    assert mask_text("shit", {"fuck"}) == "s***"


def test_lines_keep_their_times_and_only_offensive_words_change() -> None:
    original = line("what", "the", "fuck")
    (masked,) = mask_lines([original])
    assert masked.text == "what the f***"
    assert [(w.start_ms, w.end_ms) for w in masked.words] == [
        (w.start_ms, w.end_ms) for w in original.words
    ]
    assert original.text == "what the fuck"


def test_the_editor_lists_each_offensive_word_once_in_order() -> None:
    found = masked_words([line("fuck", "this", "shit"), line("fuck", "again")])
    assert [(w.word, w.shown) for w in found] == [("fuck", "f***"), ("shit", "s***")]


def test_one_letter_words_are_not_split() -> None:
    assert masked_form("x") == "x"
