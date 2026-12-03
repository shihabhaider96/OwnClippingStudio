"""Ported from the Android app's ClipFileNamerTest.kt (same cases) plus the Windows rules."""

from app.domain.clip_naming import base_name, file_name


def test_file_name_uses_original_name() -> None:
    assert file_name("holiday.mov", 1) == "holiday_clip1.mp4"
    assert file_name("my.trip.mp4", 12) == "my.trip_clip12.mp4"


def test_file_name_replaces_forbidden_characters() -> None:
    assert file_name("a/b:c.mp4", 2) == "a_b_c_clip2.mp4"


def test_blank_name_uses_fallback() -> None:
    assert file_name("", 1) == "video_clip1.mp4"
    assert file_name("   ", 1) == "video_clip1.mp4"
    assert file_name(".mp4", 1) == "video_clip1.mp4"


def test_long_name_is_shortened() -> None:
    name = file_name("x" * 500 + ".mp4", 3)
    assert len(name) <= 100
    assert name.endswith("_clip3.mp4")


def test_a_title_keeps_its_dots_when_nothing_is_stripped() -> None:
    assert file_name("Lecture 3. Intro", 1, strip_extension=False) == "Lecture 3. Intro_clip1.mp4"


def test_control_characters_and_quotes_are_replaced_and_spaces_folded() -> None:
    assert base_name('A   "great"\tvideo?', strip_extension=False) == "A _great__video_"


def test_windows_rules() -> None:
    assert base_name("CON", strip_extension=False) == "_CON"
    assert base_name("nul.txt") == "_nul"
    assert base_name("name. . ", strip_extension=False) == "name"
    assert base_name("ünï cödé 日本語", strip_extension=False) == "ünï cödé 日本語"
