"""Caption rules ported from the Android app, with the same cases.

Lines, edits, layout, staleness, the .srt file and the preview window.
"""

import pytest

from app.domain.caption_editing import apply_edit, edit_text, move_to, new_line
from app.domain.caption_layout import caption_box, effective_position
from app.domain.caption_preview import SAMPLE_START_MS, caption_window, sample_lines
from app.domain.caption_segmenter import (
    MAX_LINE_CHARS,
    MAX_LINE_MS,
    current_word_index,
    display_groups,
    group_at,
    segment,
)
from app.domain.caption_settings import CaptionPosition, CaptionSize, CaptionTemplate
from app.domain.captions import (
    CaptionLine,
    Captions,
    CaptionWord,
    clean_words,
    fingerprint_of,
    is_outdated,
)
from app.domain.clip_settings import ClipRange
from app.domain.safe_area import SafeArea
from app.domain.srt import srt_time, write_srt


def word(text: str, start: int, end: int) -> CaptionWord:
    """One timed word."""
    return CaptionWord(text, start, end)


def line(*words: tuple[str, int, int]) -> CaptionLine:
    """A line from `(text, start, end)` tuples."""
    return CaptionLine(tuple(CaptionWord(*item) for item in words))


def one_after_another(texts: list[str], each_ms: int) -> list[CaptionWord]:
    """Words that follow each other without a pause."""
    return [word(text, i * each_ms, (i + 1) * each_ms) for i, text in enumerate(texts)]


def texts_of(lines: list[CaptionLine]) -> list[str]:
    """The text of every line."""
    return [item.text for item in lines]


# --- Lines (CaptionSegmenterTest.kt) ---


def test_no_words_give_no_lines_and_blank_words_are_dropped() -> None:
    assert segment([]) == []
    words = [word("hello", 0, 300), word(" ", 300, 400), word("world", 400, 700)]
    assert texts_of(segment(words)) == ["hello world"]


def test_a_short_sentence_is_one_line_and_a_long_pause_starts_a_new_one() -> None:
    words = one_after_another(["hello", "there"], 150)
    assert len(segment(words)) == 1
    assert texts_of(segment([*words, word("again", 3000, 3300)])) == ["hello there", "again"]


def test_lines_are_limited_in_characters_and_time() -> None:
    long = segment(one_after_another(["wordword"] * 20, 100))
    assert len(long) > 1 and all(len(item.text) <= MAX_LINE_CHARS for item in long)
    slow = segment(one_after_another(["a"] * 12, 900))
    assert len(slow) > 1 and all(item.end_ms - item.start_ms <= MAX_LINE_MS for item in slow)


@pytest.mark.parametrize(("first", "second"), [("Hello.", "Next"), ("سلام\u06d4", "اگلا")])
def test_the_end_of_a_sentence_starts_a_new_line(first: str, second: str) -> None:
    assert len(segment([word(first, 0, 300), word(second, 300, 600)])) == 2


def test_every_word_is_kept_in_order() -> None:
    texts = [f"w{i}" for i in range(30)]
    lines = segment(one_after_another(texts, 200))
    assert " ".join(texts_of(lines)).split() == texts


def test_bold_pop_shows_at_most_three_words() -> None:
    lines = segment(one_after_another(list("abcdefg"), 100))
    popped = display_groups(lines, CaptionTemplate.BOLD_POP)
    assert [len(group.words) for group in popped] == [3, 3, 1]
    assert display_groups(lines, CaptionTemplate.CLASSIC) == lines


def test_the_group_and_the_word_at_a_time() -> None:
    groups = [line(("a", 0, 1000)), line(("b", 2000, 3000))]
    assert group_at(groups, 500) == groups[0]
    assert group_at(groups, 1500) is None
    assert group_at(groups, 2000) == groups[1]
    assert group_at(groups, 3000) is None
    three = line(("a", 0, 300), ("b", 300, 600), ("c", 600, 900))
    assert [current_word_index(three, t) for t in (0, 350, 5000)] == [0, 1, 2]


def test_transcribed_words_are_kept_inside_the_clip_and_never_overlap() -> None:
    words = [
        word(" one", 0, 600),
        word("two ", 500, 500),
        word("  ", 700, 800),
        word("three", 900, 9000),
        word("late", 2500, 2600),
    ]
    cleaned = clean_words(words, 2000)
    assert [item.text for item in cleaned] == ["one", "two", "three"]
    assert cleaned[1].start_ms == 600 and cleaned[1].end_ms == 601
    assert cleaned[-1].end_ms == 2000


# --- Edits keep the timing (CaptionEditingTest.kt) ---

TYPO = line(("helo", 1000, 1400), ("wrld", 1400, 2000))


def times(item: CaptionLine) -> list[tuple[int, int]]:
    """Start and end of every word of a line."""
    return [(w.start_ms, w.end_ms) for w in item.words]


def test_fixing_words_keeps_their_times() -> None:
    fixed = edit_text(TYPO, "hello world")
    assert fixed is not None and fixed.text == "hello world"
    assert times(fixed) == times(TYPO)


@pytest.mark.parametrize("text", ["hello my dear world", "a bb ccc dddd eeeee", "x"])
def test_another_number_of_words_shares_the_same_span(text: str) -> None:
    edited = edit_text(TYPO, text)
    assert edited is not None
    assert (edited.start_ms, edited.end_ms) == (1000, 2000)
    for before, after in zip(edited.words, edited.words[1:], strict=False):
        assert before.end_ms == after.start_ms and before.start_ms <= before.end_ms


def test_longer_words_get_more_time_and_spaces_are_ignored() -> None:
    shared = edit_text(line(("x", 0, 1000)), "a bbbbbbbbb")
    assert shared is not None
    first, second = shared.words
    assert second.end_ms - second.start_ms > first.end_ms - first.start_ms
    assert edit_text(TYPO, "   ") is None
    spaced = edit_text(TYPO, "  hello    world  ")
    assert spaced is not None and spaced.text == "hello world"


def test_a_new_line_is_two_seconds_inside_the_clip() -> None:
    added = new_line("hi there", 5000, 30000)
    assert added is not None and (added.start_ms, added.end_ms) == (5000, 7000)
    last = new_line("bye", 29000, 30000)
    assert last is not None and last.end_ms == 30000
    assert new_line(" ", 0, 30000) is None
    assert new_line("x", 30000, 30000) is None


def test_moving_a_line_keeps_its_length_and_stays_inside() -> None:
    moved = move_to(TYPO, 5000, 30000)
    assert (moved.start_ms, moved.end_ms) == (5000, 6000)
    assert [w.start_ms - moved.start_ms for w in moved.words] == [0, 400]
    assert move_to(TYPO, 99000, 10000).end_ms == 10000


def test_edits_change_delete_add_and_sort() -> None:
    lines = [TYPO, line(("later", 8000, 8500))]
    moved = apply_edit(lines, 0, "hello world", 9000, 30000)
    assert texts_of(moved) == ["later", "hello world"] and moved[-1].start_ms == 9000
    assert texts_of(apply_edit(lines, 0, " ", 0, 30000)) == ["later"]
    added = apply_edit([TYPO], None, "new one", 4000, 30000)
    assert texts_of(added) == ["helo wrld", "new one"]
    assert apply_edit(lines, 7, "x", 0, 30000) == lines


# --- Layout (CaptionLayoutTest.kt) ---


@pytest.mark.parametrize(("width", "height"), [(1080, 1920), (1920, 1080), (540, 960)])
@pytest.mark.parametrize("position", list(CaptionPosition))
@pytest.mark.parametrize("size", list(CaptionSize))
def test_the_caption_box_is_inside_the_safe_area(
    width: int, height: int, position: CaptionPosition, size: CaptionSize
) -> None:
    safe = SafeArea.of(width, height, is_vertical=height > width)
    area = caption_box(width, height, position, size).area
    assert area.left >= safe.left and area.right <= safe.right
    assert area.top >= safe.top and area.bottom <= safe.bottom


def test_positions_and_sizes_differ_as_expected() -> None:
    safe = SafeArea.of(1080, 1920, is_vertical=True)
    bottom = caption_box(1080, 1920, CaptionPosition.BOTTOM, CaptionSize.LARGE)
    middle = caption_box(1080, 1920, CaptionPosition.MIDDLE, CaptionSize.LARGE)
    assert bottom.area.bottom == safe.bottom and middle.area.bottom < bottom.area.bottom
    assert abs((middle.area.top - safe.top) - (safe.bottom - middle.area.bottom)) <= 1
    sizes = [
        caption_box(1080, 1920, CaptionPosition.BOTTOM, size).max_text_size for size in CaptionSize
    ]
    assert sizes == sorted(sizes) and len(set(sizes)) == 3
    assert bottom.min_text_size < bottom.max_text_size
    assert bottom.area.height >= 2 * bottom.max_text_size


def test_middle_captions_move_down_while_the_hook_is_shown() -> None:
    middle, bottom = CaptionPosition.MIDDLE, CaptionPosition.BOTTOM
    assert effective_position(middle, 500, 2000) is bottom
    assert effective_position(middle, 2000, 2000) is middle
    assert effective_position(middle, 500, 0) is middle
    assert effective_position(bottom, 500, 2000) is bottom


# --- Staleness (CaptionsTest.kt) ---

RANGES = [ClipRange(0, 30), ClipRange(30, 60)]


def test_captions_are_outdated_when_the_video_or_any_clip_changes() -> None:
    captions = Captions(fingerprint_of("video", RANGES))
    assert not is_outdated(captions, "video", RANGES)
    assert not is_outdated(None, "video", RANGES)
    assert is_outdated(captions, "video", [ClipRange(0, 30), ClipRange(31, 60)])
    assert is_outdated(captions, "video", RANGES[:1])
    assert is_outdated(captions, "other", RANGES)
    assert is_outdated(captions, "video", RANGES[::-1])


def test_lines_are_kept_per_clip_in_clip_order() -> None:
    captions = Captions("f").with_lines(2, [TYPO]).with_lines(1, [TYPO])
    assert [clip.clip_number for clip in captions.clips] == [1, 2]
    emptied = captions.with_lines(2, [])
    assert emptied.lines_of(2) == () and emptied.has_clip(2)
    assert emptied.lines_of(9) == () and not emptied.has_clip(9)


# --- Subtitle file (SrtWriterTest.kt) ---


@pytest.mark.parametrize(
    ("ms", "text"),
    [
        (0, "00:00:00,000"),
        (1500, "00:00:01,500"),
        (65009, "00:01:05,009"),
        (3723004, "01:02:03,004"),
        (-5, "00:00:00,000"),
    ],
)
def test_srt_times(ms: int, text: str) -> None:
    assert srt_time(ms) == text


def test_the_srt_file() -> None:
    lines = [line(("Hello", 1000, 1500), ("world", 1500, 2250)), line(("Bye", 4000, 4800))]
    assert write_srt(lines) == (
        "1\n00:00:01,000 --> 00:00:02,250\nHello world\n\n2\n00:00:04,000 --> 00:00:04,800\nBye\n"
    )
    assert write_srt([]) == ""
    assert "00:00:02,500 --> 00:00:03,750" in write_srt(lines, 1500)


# --- Preview window (CaptionPreviewTest.kt) ---


def test_the_preview_starts_just_before_the_first_caption() -> None:
    found = caption_window(30000, [line(("a", 8000, 9000)), line(("b", 10000, 11000))], 5000)
    assert (found.start_ms, found.end_ms) == (7500, 12500)
    assert found.lines[0].start_ms == 500


def test_the_preview_without_captions_or_near_the_end_stays_inside_the_clip() -> None:
    empty = caption_window(30000, [], 5000)
    assert (empty.start_ms, empty.end_ms, empty.lines) == (0, 5000, ())
    late = caption_window(30000, [line(("late", 29500, 30000))], 5000)
    assert late.start_ms < late.end_ms <= 30000


def test_the_sample_caption_is_spoken_word_by_word() -> None:
    lines = sample_lines("Your captions look like this")
    assert " ".join(texts_of(lines)) == "Your captions look like this"
    assert lines[0].start_ms == SAMPLE_START_MS
    assert sample_lines("   ") == []
