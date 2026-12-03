"""Ported from the Android app's VerticalFramingTest.kt (same cases)."""

import pytest

from app.domain import vertical_framing as vf


def test_is_already_vertical_detects_vertical_and_taller() -> None:
    assert vf.is_already_vertical(1080, 1920)
    assert vf.is_already_vertical(720, 1280)
    assert vf.is_already_vertical(1080, 2400)
    assert not vf.is_already_vertical(1920, 1080)
    assert not vf.is_already_vertical(1080, 1080)
    assert not vf.is_already_vertical(0, 0)


def test_crop_window_fraction_matches_aspect() -> None:
    assert vf.crop_window_fraction(1920, 1080) == pytest.approx(0.3164, abs=1e-4)
    assert vf.crop_window_fraction(1080, 1080) == pytest.approx(0.5625, abs=1e-4)
    assert vf.crop_window_fraction(1080, 1920) == 1.0
    assert vf.crop_window_fraction(0, 0) == 1.0


def test_clamp_center_keeps_window_inside() -> None:
    assert vf.clamp_center(0.0, 0.32) == pytest.approx(0.16)
    assert vf.clamp_center(1.0, 0.32) == pytest.approx(0.84)
    assert vf.clamp_center(0.4, 0.32) == pytest.approx(0.4)


def test_fixed_crop_center_follows_offset() -> None:
    assert vf.fixed_crop_center(0.32, 0.0) == pytest.approx(0.5)
    assert vf.fixed_crop_center(0.32, -1.0) == pytest.approx(0.16)
    assert vf.fixed_crop_center(0.32, 1.0) == pytest.approx(0.84)
    assert vf.fixed_crop_center(0.32, 5.0) == pytest.approx(0.84)


def test_window_center_adds_offset_to_subject_and_clamps() -> None:
    assert vf.window_center(0.3, 0.32, 0.0) == pytest.approx(0.3)
    assert vf.window_center(0.1, 0.32, 0.0) == pytest.approx(0.16)
    assert vf.window_center(0.3, 0.32, 0.5) == pytest.approx(0.3 + 0.34 * 0.5)


def test_position_slider_maps_to_offset() -> None:
    assert vf.position_to_offset(50) == 0
    assert vf.position_to_offset(0) == -1
    assert vf.position_to_offset(100) == 1
    assert vf.position_to_offset(250) == 1
    assert vf.position_to_offset(-5) == -1
