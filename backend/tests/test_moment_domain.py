"""Rules of "Find moments": sentences, boundaries, merging, ranking, signals and cold open."""

from dataclasses import replace

import pytest

from app.domain.captions import CaptionLine, CaptionWord
from app.domain.cold_open import cold_open_range, lines_with_cold_open, path_with_cold_open
from app.domain.crop_path import CropKeyframe, CropPath
from app.domain.moment_signals import (
    ReplaySegment,
    SoundProfile,
    SoundSecond,
    language_sample_offsets,
    parse_replays,
    quietest_cut,
    replay_score,
    vote_language,
)
from app.domain.moments import (
    MAX_MOMENT_MS,
    MIN_MOMENT_MS,
    Candidate,
    Moment,
    MomentCategory,
    combined_score,
    cut_times,
    fit_candidate,
    merge_candidates,
    overlap_share,
    rank,
    reranked,
    span_ms,
)
from app.domain.sentences import Sentence, split_sentences, tidy_words
from tests.moment_fakes import talk


def word(text: str, start: int, end: int) -> CaptionWord:
    """A short way to write a word."""
    return CaptionWord(text, start, end)


def candidate(first: int, last: int, score: int = 80, punch: int | None = None) -> Candidate:
    """A candidate over sentences `first` to `last`."""
    return Candidate(
        first, last, MomentCategory.STORY, score, "Title", "Hook", first if punch is None else punch
    )


def moment(name: str, start: int, end: int, score: int) -> Moment:
    """A moment spanning `start` to `end` milliseconds."""
    return Moment(name, 0, 0, start, end, MomentCategory.TIP, score, name, name, name)


def sentences_of(*spans: tuple[int, int]) -> list[Sentence]:
    """Sentences with the given times."""
    return [Sentence(i, start, end, f"s{i}", i, i) for i, (start, end) in enumerate(spans)]


def test_sentences_end_at_punctuation_and_long_pauses() -> None:
    words = [
        word("Hello", 0, 300),
        word("there.", 350, 700),
        word("No", 750, 900),
        word("stop", 950, 1200),
        word("again", 2500, 2800),
    ]
    assert [s.text for s in split_sentences(words)] == ["Hello there.", "No stop", "again"]


@pytest.mark.parametrize("ending", ["\u06d4", "\u061f", "\u0964", '."'])
def test_urdu_hindi_and_quoted_endings_end_a_sentence(ending: str) -> None:
    words = [word(f"one{ending}", 0, 300), word("two", 310, 600)]
    assert len(split_sentences(words)) == 2


def test_speech_without_pauses_is_still_cut() -> None:
    words = [word("go", n * 100, n * 100 + 90) for n in range(100)]
    sentences = split_sentences(words)
    assert [s.last_word - s.first_word + 1 for s in sentences] == [45, 45, 10]


def test_words_are_made_safe() -> None:
    tidy = tidy_words([word(" a ", 100, 500), word("  ", 500, 600), word("b", 300, 200)])
    assert tidy == [word("a", 100, 500), word("b", 500, 501)]


def test_cuts_keep_a_little_silence_and_never_touch_another_word() -> None:
    words = [word("a.", 0, 1000), word("b.", 1100, 2000), word("c.", 2100, 3000)]
    sentences = split_sentences(words)
    assert cut_times(words, sentences, 1, 1, 10_000) == (1000, 2100)
    assert cut_times(words, sentences, 0, 2, 3100) == (0, 3100)


def test_cuts_with_room_use_the_margins() -> None:
    words = talk(3)
    sentences = split_sentences(words)
    start, end = cut_times(words, sentences, 1, 1, 60_000)
    assert (start, end) == (sentences[1].start_ms - 150, sentences[1].end_ms + 300)


def test_a_short_candidate_grows_by_whole_sentences() -> None:
    sentences = split_sentences(talk(10))
    [fitted] = fit_candidate(sentences, candidate(4, 4))
    assert span_ms(sentences, fitted.first, fitted.last) >= MIN_MOMENT_MS
    assert fitted.first <= 4 <= fitted.last
    assert fitted.punch == 4 or fitted.first <= fitted.punch <= fitted.last


def test_a_short_candidate_grows_across_the_shorter_pause() -> None:
    sentences = sentences_of((0, 8000), (12_000, 20_000), (20_200, 30_000))
    [fitted] = fit_candidate(sentences, candidate(1, 1))
    assert (fitted.first, fitted.last) == (1, 2)


def test_a_candidate_surrounded_by_silence_is_dropped() -> None:
    sentences = sentences_of((0, 2000), (20_000, 23_000), (50_000, 52_000))
    assert fit_candidate(sentences, candidate(1, 1)) == []


def test_a_long_candidate_is_split_at_its_longest_pause() -> None:
    spans = [(n * 10_000, n * 10_000 + 9000) for n in range(12)]
    spans[6:] = [(start + 2000, end + 2000) for start, end in spans[6:]]
    sentences = sentences_of(*spans)
    parts = fit_candidate(sentences, candidate(0, 11, punch=8))
    assert [(p.first, p.last) for p in parts] == [(0, 5), (6, 11)]
    assert [p.punch for p in parts] == [0, 8]
    assert all(span_ms(sentences, p.first, p.last) <= MAX_MOMENT_MS for p in parts)


def test_candidates_out_of_range_are_clamped() -> None:
    sentences = split_sentences(talk(5))
    [fitted] = fit_candidate(sentences, candidate(-3, 99))
    assert (fitted.first, fitted.last) == (0, 4)


def test_overlap_is_measured_against_the_shorter_span() -> None:
    assert overlap_share((0, 100), (50, 100)) == 1.0
    assert overlap_share((0, 100), (80, 180)) == pytest.approx(0.2)
    assert overlap_share((0, 100), (200, 300)) == 0.0


def test_overlapping_candidates_become_one_with_the_better_judgement() -> None:
    sentences = split_sentences(talk(20))
    merged = merge_candidates(
        sentences, [candidate(0, 4, 60), candidate(1, 5, 90), candidate(10, 14, 70)]
    )
    assert [(c.first, c.last, c.score) for c in merged] == [(0, 5, 90), (10, 14, 70)]


def test_a_union_that_is_too_long_keeps_the_better_candidate() -> None:
    sentences = split_sentences(talk(40))
    merged = merge_candidates(sentences, [candidate(0, 15, 90), candidate(5, 25, 60)])
    assert [(c.first, c.last) for c in merged] == [(0, 15)]


def test_the_combined_score_leaves_missing_signals_out() -> None:
    assert combined_score(80, None, None) == 80
    assert combined_score(80, 60, 40) == 68
    assert combined_score(80, 40, None) == 70


def test_the_ranking_hides_weak_and_overlapping_moments_and_preselects_the_best() -> None:
    moments = [
        moment("weak", 0, 20_000, 54),
        moment("fine", 100_000, 120_000, 60),
        moment("best", 200_000, 220_000, 95),
        moment("echo", 205_000, 225_000, 90),
    ]
    ranked = rank(moments)
    assert [(m.id, m.selected) for m in ranked] == [("best", True), ("fine", False)]


def test_the_ranking_shows_at_most_twenty_and_preselects_at_most_ten() -> None:
    moments = [moment(str(n), n * 30_000, n * 30_000 + 20_000, 90) for n in range(25)]
    ranked = rank(moments)
    assert len(ranked) == 20
    assert sum(m.selected for m in ranked) == 10


def test_the_list_is_never_empty_when_nothing_reaches_the_limit() -> None:
    moments = [moment(str(n), n * 30_000, n * 30_000 + 20_000, 30 + n) for n in range(8)]
    ranked = rank(moments)
    assert [m.id for m in ranked] == ["7", "6", "5", "4", "3"]
    assert all(m.lower_confidence and not m.selected for m in ranked)


def test_possible_moments_still_never_overlap_and_an_empty_search_stays_empty() -> None:
    echoes = [
        moment("a", 0, 20_000, 40),
        moment("b", 5_000, 25_000, 39),
        moment("c", 90_000, 110_000, 38),
    ]
    assert [m.id for m in rank(echoes)] == ["a", "c"]
    assert rank([]) == []


def test_possible_moments_only_appear_when_nothing_reaches_the_limit() -> None:
    moments = [moment("good", 0, 20_000, 60), moment("weak", 100_000, 120_000, 40)]
    ranked = rank(moments)
    assert [(m.id, m.lower_confidence) for m in ranked] == [("good", False)]


def test_show_more_lowers_the_limit() -> None:
    moments = [moment("good", 0, 20_000, 60), moment("middle", 100_000, 120_000, 40)]
    assert [m.id for m in rank(moments, show_more=True)] == ["good", "middle"]
    assert not any(m.lower_confidence for m in rank(moments, show_more=True))


def test_changing_the_limit_keeps_ticks_and_edits_of_moments_that_stay() -> None:
    moments = [moment("good", 0, 20_000, 60), moment("middle", 100_000, 120_000, 40)]
    shown = [replace(m, selected=True, hook="Mine") for m in rank(moments)]
    again = reranked(shown, moments, show_more=True)
    assert [(m.id, m.selected, m.hook) for m in again] == [
        ("good", True, "Mine"),
        ("middle", False, "middle"),
    ]


def test_a_moment_that_becomes_possible_keeps_the_tick_the_person_gave_it() -> None:
    moments = [moment("middle", 100_000, 120_000, 40)]
    shown = [replace(m, selected=True) for m in rank(moments, show_more=True)]
    again = reranked(shown, moments, show_more=False)
    assert [(m.id, m.selected, m.lower_confidence) for m in again] == [("middle", True, True)]


def test_heatmap_entries_that_make_no_sense_are_ignored() -> None:
    good = {"start_time": 10, "end_time": 20, "value": 0.5}
    data = [
        {**good, "start_time": 30, "end_time": 40},
        good,
        {**good, "value": 3},
        {**good, "end_time": 5},
        {**good, "value": True},
        {"start_time": 1},
        "junk",
    ]
    assert parse_replays(data) == [ReplaySegment(10, 20, 0.5), ReplaySegment(30, 40, 0.5)]
    assert parse_replays(None) == []
    assert parse_replays({"start_time": 1}) == []


def test_the_replay_score_compares_a_span_with_the_rest_and_ignores_the_opening() -> None:
    segments = [ReplaySegment(n * 10, n * 10 + 10, n / 10) for n in range(10)]
    segments[0] = ReplaySegment(0, 10, 1.0)
    low = replay_score(segments, 10_000, 20_000, 500)
    high = replay_score(segments, 90_000, 100_000, 500)
    assert low is not None and high is not None
    assert 20 <= low < 60 < high <= 100
    assert replay_score(segments, 0, 10_000, 500) is None
    assert replay_score([], 0, 10_000, 500) is None


def test_a_loud_lively_part_scores_higher_than_a_dull_one() -> None:
    seconds = [SoundSecond(-35.0)] * 100
    seconds[20:40] = [SoundSecond(-15.0, 0.8)] * 20
    profile = SoundProfile(seconds, talk(20))
    lively = profile.score(20_000, 40_000)
    dull = profile.score(60_000, 80_000)
    assert lively is not None and dull is not None
    assert lively > dull + 20
    assert profile.score(500_000, 520_000) is None
    assert SoundProfile((), ()).score(0, 1000) is None


def test_long_recordings_are_cut_where_it_is_quiet() -> None:
    levels = [-20.0] * 100
    levels[53] = -60.0
    assert quietest_cut(levels, 50, 5) == 53
    assert quietest_cut(levels, 20, 5) == 20
    assert quietest_cut(levels, 200, 5) == 100


def test_the_language_is_guessed_from_places_all_over_the_video() -> None:
    assert language_sample_offsets(100) == [0.0]
    assert language_sample_offsets(1000) == [100.0, 300.0, 500.0, 700.0, 900.0]
    assert language_sample_offsets(160)[-1] == 130.0


def test_the_language_vote_is_not_misled_by_one_sample() -> None:
    samples = [{"cy": 0.77, "en": 0.1}, {"en": 0.95}, {"en": 0.92}]
    assert vote_language(samples) == "en"
    assert vote_language([]) is None


def test_urdu_and_hindi_are_counted_together() -> None:
    samples = [{"ur": 0.45, "hi": 0.48}, {"en": 0.6, "ur": 0.3}, {"ur": 0.5, "hi": 0.2}]
    assert vote_language(samples) == "ur"


def test_the_cold_open_plays_two_to_three_seconds_from_the_punch_line() -> None:
    words = talk(4)
    punch = 16
    found = cold_open_range(words, punch, (0, 20_000))
    assert found is not None
    start, end = found
    assert start <= words[punch].start_ms
    assert 2000 <= end - start <= 3500
    assert all(not w.start_ms < start < w.end_ms and not w.start_ms < end < w.end_ms for w in words)


def test_a_punch_line_at_the_end_is_led_into() -> None:
    words = talk(4)
    found = cold_open_range(words, len(words) - 1, (0, words[-1].end_ms + 300))
    assert found is not None
    assert found[1] - found[0] >= 2000


def test_no_cold_open_when_the_moment_already_starts_with_the_line() -> None:
    words = talk(4)
    assert cold_open_range(words, 1, (0, 20_000)) is None
    assert cold_open_range([], 0, (0, 20_000)) is None


def test_captions_repeat_the_opening_and_move_the_rest_back() -> None:
    lines = (
        CaptionLine((word("start", 0, 400),)),
        CaptionLine((word("punch", 5000, 5400), word("line", 5500, 6000))),
    )
    combined = lines_with_cold_open(lines, 5000, 2000)
    assert [(line.start_ms, line.text) for line in combined] == [
        (0, "punch line"),
        (2000, "start"),
        (7000, "punch line"),
    ]


def test_the_camera_path_jumps_from_the_opening_to_the_start() -> None:
    path = CropPath((CropKeyframe(0, 0.2), CropKeyframe(10_000, 0.8)))
    combined = path_with_cold_open(path, 5000, 2000)
    assert combined.center_at(0) == pytest.approx(0.5)
    assert combined.center_at(1999) == pytest.approx(path.center_at(6999))
    assert combined.center_at(2000) == pytest.approx(0.2)
    assert combined.center_at(12_000) == pytest.approx(0.8)
    times = [frame.time_ms for frame in combined.keyframes]
    assert times == sorted(times)


def test_a_moment_knows_its_length() -> None:
    assert replace(moment("a", 1000, 4000, 60), selected=True).length_ms == 3000
