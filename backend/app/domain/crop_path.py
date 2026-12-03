"""The camera path of "Follow the person": where the 9:16 window is at every moment of a clip.

Ported from the Android app (`CropPath.kt`, `SubjectTracking.kt`, `PlanCropPathUseCase.kt`) with the
same smoothing, dead zone, pan-speed limit, clamping and test cases. Pure Python: no OpenCV, no
FFmpeg. Times are milliseconds since the start of the clip.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.vertical_framing import clamp_center, offset_shift

# A face at least this much as large as the largest face counts as "equally large".
_SIMILAR_SIZE_RATIO = 0.8
_FRAME_CENTER = 0.5
_MILLIS_PER_SECOND = 1000.0


@dataclass(frozen=True, slots=True)
class CropKeyframe:
    """One point of a crop path: the window centre (0..1) at `time_ms`."""

    time_ms: int
    center: float


@dataclass(frozen=True, slots=True)
class CropPath:
    """Keyframes joined by straight lines. A path with one keyframe is a fixed crop."""

    keyframes: tuple[CropKeyframe, ...]

    def __post_init__(self) -> None:
        """A path needs at least one keyframe."""
        if not self.keyframes:
            raise ValueError("A crop path needs at least one keyframe")

    def center_at(self, time_ms: float) -> float:
        """The window centre at a moment; before the first and after the last keyframe it holds."""
        frames = self.keyframes
        following = next((i for i, frame in enumerate(frames) if frame.time_ms >= time_ms), None)
        if following is None:
            return frames[-1].center
        if following == 0:
            return frames[0].center
        before, after = frames[following - 1], frames[following]
        span = after.time_ms - before.time_ms
        if span <= 0:
            return after.center
        return before.center + (after.center - before.center) * (time_ms - before.time_ms) / span

    @staticmethod
    def fixed(center: float) -> CropPath:
        """A path that never moves."""
        return CropPath((CropKeyframe(0, center),))


@dataclass(frozen=True, slots=True)
class CropPathParams:
    """How the virtual camera behaves. The defaults feel calm.

    `dead_zone`: the speaker must move more than this (fraction of the frame width) from the camera
    centre before the camera follows. `max_pan_per_second`: the fastest the camera moves, as a
    fraction of the frame width per second.
    """

    sample_interval_ms: int = 400
    smoothing_samples: int = 5
    dead_zone: float = 0.04
    max_pan_per_second: float = 0.25


@dataclass(frozen=True, slots=True)
class FaceBox:
    """A face found in one frame; every number is a fraction of the frame (0..1)."""

    center_x: float
    center_y: float
    size: float


@dataclass(frozen=True, slots=True)
class SubjectSample:
    """Where the speaker was at one moment; `center_x` is `None` when no face was found."""

    time_ms: int
    center_x: float | None


def pick_subject(faces: list[FaceBox]) -> float | None:
    """Choose the speaker: the largest face; among about-equal ones the most central.

    Returns the face's horizontal centre, or `None` without faces.
    """
    if not faces:
        return None
    largest = max(face.size for face in faces)
    similar = [face for face in faces if face.size >= largest * _SIMILAR_SIZE_RATIO]
    return min(similar, key=lambda face: abs(face.center_x - _FRAME_CENTER)).center_x


def plan_crop_path(
    samples: list[SubjectSample],
    window_fraction: float,
    offset: float,
    params: CropPathParams | None = None,
) -> CropPath | None:
    """Turn raw speaker positions into a calm camera path.

    Steps: fill gaps (hold the last position), average out jitter, ignore small movements (dead
    zone), limit the pan speed, keep the window inside the frame, add the person's offset.

    Returns `None` when no face was found in the whole clip, which means a plain centre crop.
    """
    settings = params or CropPathParams()
    filled = _fill_gaps(samples)
    if filled is None:
        return None
    smoothed = _moving_average(filled, settings.smoothing_samples)
    followed = _follow(samples, smoothed, window_fraction, settings)
    shift = offset_shift(window_fraction, offset)
    return CropPath(
        tuple(
            CropKeyframe(sample.time_ms, clamp_center(followed[i] + shift, window_fraction))
            for i, sample in enumerate(samples)
        )
    )


def _fill_gaps(samples: list[SubjectSample]) -> list[float] | None:
    """A gap keeps the last known position; a gap at the start takes the first known one."""
    last = next((s.center_x for s in samples if s.center_x is not None), None)
    if last is None:
        return None
    filled: list[float] = []
    for sample in samples:
        if sample.center_x is not None:
            last = sample.center_x
        filled.append(last)
    return filled


def _moving_average(values: list[float], window: int) -> list[float]:
    """Average each value with its neighbours, which removes face detector jitter."""
    radius = (max(window, 1) - 1) // 2
    result: list[float] = []
    for index in range(len(values)):
        part = values[max(index - radius, 0) : min(index + radius, len(values) - 1) + 1]
        result.append(sum(part) / len(part))
    return result


def _follow(
    samples: list[SubjectSample],
    targets: list[float],
    window_fraction: float,
    params: CropPathParams,
) -> list[float]:
    """Move a virtual camera toward the targets with a dead zone and a speed limit."""
    camera = clamp_center(targets[0], window_fraction)
    path: list[float] = []
    for index, target in enumerate(targets):
        if index > 0:
            seconds = (samples[index].time_ms - samples[index - 1].time_ms) / _MILLIS_PER_SECOND
            distance = clamp_center(target, window_fraction) - camera
            if abs(distance) > params.dead_zone:
                step = min(abs(distance), params.max_pan_per_second * seconds)
                camera += step if distance > 0 else -step
        path.append(camera)
    return path


def simplify_path(path: CropPath, tolerance: float = 0.0005) -> CropPath:
    """Drop keyframes that lie on the straight line between their neighbours.

    The camera holds still most of the time, so this shrinks the FFmpeg expression a lot without
    changing where the window is (within `tolerance`, a fraction of the frame width).
    """
    frames = path.keyframes
    if len(frames) <= 2:
        return path
    kept = [frames[0]]
    for index in range(1, len(frames) - 1):
        before, here, after = kept[-1], frames[index], frames[index + 1]
        span = after.time_ms - before.time_ms
        expected = (
            before.center + (after.center - before.center) * (here.time_ms - before.time_ms) / span
        )
        if abs(expected - here.center) > tolerance:
            kept.append(here)
    kept.append(frames[-1])
    return CropPath(tuple(kept))
