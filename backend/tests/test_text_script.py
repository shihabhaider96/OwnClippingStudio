"""Scripts of the template texts: which font, which direction, how a line is drawn."""

import pytest

from app.domain.part_numbering import PartNumbering
from app.domain.style_layout import Font, font_for, teaser_card_lines, title_card_lines, wrap_text
from app.domain.text_script import (
    Script,
    can_split,
    dominant_script,
    drawing_pieces,
    is_right_to_left,
    script_runs,
)
from tests.test_style_layout import FakeMetrics

URDU = "یہ ویڈیو ضرور دیکھیں"
HINDI = "यह वीडियो ज़रूर देखें"


@pytest.mark.parametrize(
    ("text", "script", "font"),
    [
        ("Wait for it… 100%", Script.LATIN, Font.ANTON),
        ("Ünïcödé", Script.LATIN, Font.ANTON),
        ("", Script.LATIN, Font.ANTON),
        (URDU, Script.ARABIC, Font.NASKH),
        ("Part 2 آ رہا ہے", Script.ARABIC, Font.NASKH),
        (HINDI, Script.DEVANAGARI, Font.DEVANAGARI),
        ("Top 5 हिन्दी Tips", Script.DEVANAGARI, Font.DEVANAGARI),
    ],
)
def test_the_script_of_a_text_picks_its_font(text: str, script: Script, font: Font) -> None:
    assert dominant_script(text) is script
    assert font_for(text, Font.ANTON) is font


def test_the_first_letter_decides_the_direction() -> None:
    assert is_right_to_left(URDU) and is_right_to_left("100% پکا")
    assert not is_right_to_left("PUBG کیسے کھیلیں")
    assert not is_right_to_left(HINDI) and not is_right_to_left("2024!")


def test_runs_keep_shared_characters_with_the_letters_before_them() -> None:
    assert script_runs("5 क्या Tips!") == ((Script.DEVANAGARI, "5 क्या "), (Script.LATIN, "Tips!"))
    assert script_runs("123") == ((Script.LATIN, "123"),)


def test_only_a_hindi_line_with_a_latin_start_is_drawn_in_two_pieces() -> None:
    assert drawing_pieces("Top 5 हिन्दी Tips") == ("Top 5 ", "हिन्दी Tips")
    for line in (HINDI, "5 क्या Tips", "Part 2 آ رہا ہے", URDU, "Plain words"):
        assert drawing_pieces(line) == (line,)


def test_a_long_word_is_never_split_inside_a_letter() -> None:
    word = "क्षत्रिय" * 4
    lines = wrap_text(word, Font.DEVANAGARI, 10, 40, FakeMetrics(), break_words=True)
    assert lines is not None and "".join(lines) == word and len(lines) > 1
    cut = 0
    for line in lines[:-1]:
        cut += len(line)
        assert can_split(word, cut), line


def test_every_line_of_an_urdu_text_keeps_its_direction() -> None:
    lines = title_card_lines(f"{URDU} PUBG {URDU}", 540, 960, FakeMetrics())
    assert len(lines) > 1
    assert all(line.right_to_left and line.font is Font.NASKH for line in lines)


def test_an_urdu_headline_keeps_the_latin_part_line() -> None:
    lines = teaser_card_lines(URDU, PartNumbering(1, 4), 1080, 1920, FakeMetrics())
    assert lines[0].font is Font.NASKH
    assert lines[-1].font is Font.BEBAS and not lines[-1].right_to_left
