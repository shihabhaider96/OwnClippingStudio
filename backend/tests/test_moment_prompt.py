"""What the model is asked in the second check and how its answer is read."""

import json

import pytest

from app.domain.moment_prompt import (
    MAX_SCORE_CHANGE,
    PROMPT_VERSION,
    REVIEW_SCHEMA,
    REVIEW_SYSTEM,
    SEARCH_SYSTEM,
    InvalidAnswerError,
    parse_review,
    review_prompt,
)
from app.domain.moments import Candidate, MomentCategory
from app.domain.sentences import Sentence

SHOWN = (0, 9)


def answer(**changes: object) -> str:
    """A usable answer of the second check; `changes` replace single fields."""
    data = {
        "summary": "Short summary.",
        "start": 2,
        "end": 5,
        "self_contained": True,
        "change": 0,
        "category": "story",
        "title": "Title",
        "hook": "Hook",
        "punch": 4,
        **changes,
    }
    return json.dumps(data, ensure_ascii=False)


def test_the_score_of_the_check_is_the_first_score_moved_by_the_change() -> None:
    assert parse_review(answer(change=8), SHOWN, 60).candidate.score == 68
    assert parse_review(answer(change=-12), SHOWN, 60).candidate.score == 48


def test_the_change_is_limited_so_both_checks_stay_on_one_scale() -> None:
    assert parse_review(answer(change=99), SHOWN, 60).candidate.score == 60 + MAX_SCORE_CHANGE
    assert parse_review(answer(change=-99), SHOWN, 60).candidate.score == 60 - MAX_SCORE_CHANGE
    assert parse_review(answer(change=40), SHOWN, 90).candidate.score == 100


def test_a_check_without_a_change_or_a_verdict_is_unusable() -> None:
    for broken in ("not json", answer(change="a lot"), answer(self_contained="yes")):
        with pytest.raises(InvalidAnswerError):
            parse_review(broken, SHOWN, 60)


def test_sentences_outside_what_was_shown_are_unusable() -> None:
    with pytest.raises(InvalidAnswerError):
        parse_review(answer(start=2, end=30), SHOWN, 60)


def test_urdu_titles_and_hooks_are_kept_as_written() -> None:
    review = parse_review(answer(title="استخارہ کا مطلب", hook="دل پھیر دو"), SHOWN, 60)
    assert (review.candidate.title, review.candidate.hook) == ("استخارہ کا مطلب", "دل پھیر دو")


def test_the_instructions_work_for_any_language_and_say_where_the_scale_comes_from() -> None:
    for text in (SEARCH_SYSTEM, REVIEW_SYSTEM):
        assert "any language" in text and "Urdu" in text and "Hindi" in text
    assert "first score" in REVIEW_SYSTEM
    assert "calm" in REVIEW_SYSTEM


def test_the_answer_is_asked_in_reading_order_with_the_summary_first() -> None:
    assert list(REVIEW_SCHEMA["properties"])[:3] == ["summary", "start", "end"]


def test_the_check_shows_the_first_score_and_the_surroundings() -> None:
    sentences = [Sentence(i, i * 5_000, i * 5_000 + 4_000, f"line {i}", i, i) for i in range(10)]
    clip = Candidate(3, 5, MomentCategory.TIP, 72, "T", "H", 4)
    prompt = review_prompt(sentences, clip)
    assert prompt.startswith("First score: 72")
    assert "CLIP START" in prompt and "CLIP END" in prompt


def test_kept_results_are_tied_to_the_prompt_version() -> None:
    assert PROMPT_VERSION >= 2
