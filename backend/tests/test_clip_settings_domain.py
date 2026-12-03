"""Tests for the clip split math and validation, driven by the cases shared with the frontend."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.domain import clip_settings as cs

CASES: dict[str, list[dict[str, Any]]] = json.loads(
    (Path(__file__).resolve().parents[2] / "shared" / "clip-split-cases.json").read_text("utf-8")
)


def as_ranges(pairs: list[list[int]]) -> list[cs.ClipRange]:
    """Turn `[[0, 30]]` into clip ranges."""
    return [cs.ClipRange(start, end) for start, end in pairs]


@pytest.mark.parametrize("case", CASES["visibleLengths"])
def test_visible_lengths(case: dict[str, Any]) -> None:
    assert list(cs.visible_lengths(case["total"])) == case["expected"]


@pytest.mark.parametrize("case", CASES["resolveLength"])
def test_resolve_length(case: dict[str, Any]) -> None:
    assert cs.resolve_length(case["selected"], case["total"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["availableCount"])
def test_available_clip_count(case: dict[str, Any]) -> None:
    assert cs.available_clip_count(case["total"], case["length"], case["start"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["maxCount"])
def test_max_clip_count(case: dict[str, Any]) -> None:
    assert cs.max_clip_count(case["total"], case["length"], case["start"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["visibleCounts"])
def test_visible_counts(case: dict[str, Any]) -> None:
    assert list(cs.visible_counts(case["max"])) == case["expected"]


@pytest.mark.parametrize("case", CASES["resolveCount"])
def test_resolve_count(case: dict[str, Any]) -> None:
    assert cs.resolve_count(case["selected"], case["max"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["split"])
def test_split_clips(case: dict[str, Any]) -> None:
    clips = cs.split_clips(case["total"], case["length"], case["count"], case["start"])
    assert clips == as_ranges(case["expected"])


@pytest.mark.parametrize("case", CASES["lastShort"])
def test_last_clip_is_short(case: dict[str, Any]) -> None:
    assert cs.last_clip_is_short(as_ranges(case["clips"]), case["length"]) is case["expected"]


@pytest.mark.parametrize("case", CASES["manualClipError"])
def test_manual_clip_error(case: dict[str, Any]) -> None:
    problem = cs.manual_clip_error(case["start"], case["end"], case["total"])
    assert (problem.value if problem else None) == case["expected"]


def test_whole_seconds_rounds_down() -> None:
    assert cs.whole_seconds(125.9) == 125
    assert cs.whole_seconds(-3) == 0


def code_of(settings: cs.ClipSettings, total: int = 100, vertical: bool = False) -> str | None:
    """The error code `validate_settings` raises, or `None`."""
    try:
        cs.validate_settings(settings, total, vertical)
    except cs.SettingsError as error:
        return error.code.value
    return None


def test_default_settings_are_valid() -> None:
    assert code_of(cs.ClipSettings(source_id="a", clip_count=3)) is None


def test_manual_rules() -> None:
    manual = cs.SplitMode.MANUAL
    assert code_of(cs.ClipSettings("a", manual)) == "no_clips"
    ok = (cs.ClipRange(0, 10),)
    assert code_of(cs.ClipSettings("a", manual, manual_clips=ok)) is None
    bad = (cs.ClipRange(5, 5),)
    assert code_of(cs.ClipSettings("a", manual, manual_clips=bad)) == "clip_not_before_end"
    outside = (cs.ClipRange(90, 120),)
    assert code_of(cs.ClipSettings("a", manual, manual_clips=outside)) == "clip_out_of_range"
    many = tuple(cs.ClipRange(0, 1) for _ in range(101))
    assert code_of(cs.ClipSettings("a", manual, manual_clips=many)) == "too_many_clips"


def test_auto_rules() -> None:
    assert code_of(cs.ClipSettings("a", length_seconds=0)) == "bad_length"
    assert code_of(cs.ClipSettings("a", length_seconds=101)) == "bad_length"
    assert code_of(cs.ClipSettings("a", start_from=100)) == "bad_start"
    assert code_of(cs.ClipSettings("a", clip_count=5, length_seconds=60)) == "bad_count"
    assert code_of(cs.ClipSettings("a", clip_count=0)) == "bad_count"


def test_crop_position_and_vertical_source() -> None:
    assert code_of(cs.ClipSettings("a", crop_position=101)) == "bad_crop_position"
    assert code_of(cs.ClipSettings("a"), vertical=True) == "vertical_mode_on_vertical_source"
    original = cs.ClipSettings("a", clip_count=3, output_mode=cs.OutputMode.ORIGINAL)
    assert code_of(original, vertical=True) is None


def test_clips_of_follows_the_split_mode() -> None:
    auto = cs.ClipSettings("a", clip_count=2)
    assert cs.clips_of(auto, 100) == [cs.ClipRange(0, 30), cs.ClipRange(30, 60)]
    manual = cs.ClipSettings("a", cs.SplitMode.MANUAL, manual_clips=(cs.ClipRange(4, 9),))
    assert cs.clips_of(manual, 100) == [cs.ClipRange(4, 9)]
