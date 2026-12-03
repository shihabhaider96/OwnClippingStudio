"""Ported from the Android app's CropPathTest.kt and PlanCropPathUseCaseTest.kt (same cases)."""

from itertools import pairwise

import pytest

from app.domain.crop_path import (
    CropKeyframe,
    CropPath,
    CropPathParams,
    FaceBox,
    SubjectSample,
    pick_subject,
    plan_crop_path,
    simplify_path,
)

WINDOW = 0.32
RAW = CropPathParams(smoothing_samples=1)


def samples(*centers: float | None) -> list[SubjectSample]:
    """Samples 400 ms apart."""
    return [SubjectSample(index * 400, center) for index, center in enumerate(centers)]


def centers(path: CropPath | None) -> list[float]:
    """The window centre of every keyframe."""
    assert path is not None
    return [frame.center for frame in path.keyframes]


def test_center_at_interpolates() -> None:
    path = CropPath((CropKeyframe(0, 0.2), CropKeyframe(1000, 0.6)))
    assert path.center_at(0) == pytest.approx(0.2)
    assert path.center_at(500) == pytest.approx(0.4)
    assert path.center_at(1000) == pytest.approx(0.6)


def test_center_at_holds_outside_the_keyframes() -> None:
    path = CropPath((CropKeyframe(400, 0.2), CropKeyframe(800, 0.6)))
    assert path.center_at(0) == 0.2
    assert path.center_at(5000) == 0.6


def test_fixed_never_moves() -> None:
    assert CropPath.fixed(0.3).center_at(123_456) == 0.3


def test_empty_path_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least one keyframe"):
        CropPath(())


def test_pick_subject_no_faces_is_none() -> None:
    assert pick_subject([]) is None


def test_pick_subject_prefers_largest_face() -> None:
    assert pick_subject([FaceBox(0.8, 0.4, 0.05), FaceBox(0.3, 0.4, 0.2)]) == 0.3


def test_pick_subject_similar_sizes_prefers_central() -> None:
    faces = [FaceBox(0.1, 0.4, 0.2), FaceBox(0.45, 0.4, 0.17), FaceBox(0.9, 0.4, 0.19)]
    assert pick_subject(faces) == 0.45


def test_pick_subject_small_central_face_does_not_win() -> None:
    assert pick_subject([FaceBox(0.5, 0.4, 0.05), FaceBox(0.2, 0.4, 0.2)]) == 0.2


def test_no_face_anywhere_returns_none() -> None:
    assert plan_crop_path(samples(None, None, None), WINDOW, 0.0) is None
    assert plan_crop_path([], WINDOW, 0.0) is None


def test_steady_speaker_stays_put() -> None:
    assert centers(plan_crop_path(samples(0.5, 0.5, 0.5), WINDOW, 0.0, RAW)) == [0.5, 0.5, 0.5]


def test_keyframes_match_sample_times() -> None:
    path = plan_crop_path(samples(0.4, 0.4, 0.4), WINDOW, 0.0, RAW)
    assert path is not None
    assert [frame.time_ms for frame in path.keyframes] == [0, 400, 800]


def test_gap_holds_last_position() -> None:
    path = plan_crop_path(samples(0.3, None, None, 0.3), WINDOW, 0.0, RAW)
    assert centers(path) == pytest.approx([0.3, 0.3, 0.3, 0.3])


def test_leading_gap_uses_first_known_position() -> None:
    path = plan_crop_path(samples(None, None, 0.7, 0.7), WINDOW, 0.0, RAW)
    assert centers(path) == pytest.approx([0.7, 0.7, 0.7, 0.7])


def test_small_movements_are_ignored() -> None:
    path = plan_crop_path(samples(0.5, 0.52, 0.48, 0.53, 0.47), WINDOW, 0.0, RAW)
    assert all(center == 0.5 for center in centers(path))


def test_big_jump_is_limited_by_pan_speed() -> None:
    path = centers(plan_crop_path(samples(0.3, 0.8, 0.8, 0.8, 0.8, 0.8), WINDOW, 0.0, RAW))
    assert path[0] == pytest.approx(0.3)
    assert path[1] == pytest.approx(0.4)
    assert path[2] == pytest.approx(0.5)
    assert all(after - before <= 0.1001 for before, after in pairwise(path))
    assert path[-1] == pytest.approx(0.8)


def test_speaker_at_edge_is_clamped() -> None:
    left = centers(plan_crop_path(samples(0.0, 0.0), WINDOW, 0.0, RAW))
    right = centers(plan_crop_path(samples(1.0, 1.0), WINDOW, 0.0, RAW))
    assert all(center == pytest.approx(0.16) for center in left)
    assert all(center == pytest.approx(0.84) for center in right)


def test_offset_is_added_and_clamped() -> None:
    shifted = centers(plan_crop_path(samples(0.5, 0.5), WINDOW, -0.5, RAW))
    far_right = centers(plan_crop_path(samples(0.5, 0.5), WINDOW, 1.0, RAW))
    assert shifted[0] == pytest.approx(0.33)
    assert far_right[0] == pytest.approx(0.84)


def test_smoothing_removes_jitter() -> None:
    jitter = samples(0.4, 0.5, 0.4, 0.5, 0.4, 0.5, 0.4, 0.5)
    smooth = centers(plan_crop_path(jitter, WINDOW, 0.0, CropPathParams(smoothing_samples=5)))
    assert max(smooth) - min(smooth) <= 0.04


def test_one_face_is_enough() -> None:
    assert plan_crop_path(samples(None, 0.6, None), WINDOW, 0.0, RAW) is not None


def test_simplify_drops_points_on_a_straight_line_and_keeps_the_ends() -> None:
    path = CropPath(
        (
            CropKeyframe(0, 0.5),
            CropKeyframe(400, 0.5),
            CropKeyframe(800, 0.5),
            CropKeyframe(1200, 0.6),
            CropKeyframe(1600, 0.7),
            CropKeyframe(2000, 0.7),
        )
    )
    simple = simplify_path(path)
    assert [frame.time_ms for frame in simple.keyframes] == [0, 800, 1600, 2000]
    for moment in range(0, 2001, 100):
        assert simple.center_at(moment) == pytest.approx(path.center_at(moment), abs=1e-3)


def test_simplify_leaves_short_paths_alone() -> None:
    assert simplify_path(CropPath.fixed(0.5)) == CropPath.fixed(0.5)
