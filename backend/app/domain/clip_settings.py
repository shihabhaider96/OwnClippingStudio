"""Clip settings of the second step: how the video is cut and how the clips are framed.

Pure Python. Times are seconds: whole ones for auto split and manual clips, with milliseconds for
found moments, which must start and end between two words. The same rules are mirrored in the
frontend (`src/features/clip-settings/splitMath.ts`) for instant feedback; both are tested with the
shared cases in `shared/clip-split-cases.json`, so they cannot drift apart.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

PRESET_LENGTHS = (15, 30, 45, 60, 90)
PRESET_COUNTS = (2, 5, 10, 15, 20)
DEFAULT_LENGTH = 30
DEFAULT_COUNT = 5
MAX_CLIPS = 100
MIN_CLIP_SECONDS = 1
DEFAULT_CROP_POSITION = 50


class SplitMode(StrEnum):
    """How the clip ranges are chosen."""

    AUTO = "auto"
    MANUAL = "manual"
    # Clips are the moments the person picked from "Find moments".
    MOMENTS = "moments"


class OutputMode(StrEnum):
    """How each clip is framed for a vertical (9:16) screen."""

    ORIGINAL = "original"
    FIT_BLUR = "fit_blur"
    FOLLOW_PERSON = "follow_person"
    CENTER_CROP = "center_crop"

    @property
    def is_vertical(self) -> bool:
        """True for the modes that make a 9:16 picture (all but `ORIGINAL`)."""
        return self is not OutputMode.ORIGINAL


class SettingsErrorCode(StrEnum):
    """Why clip settings were refused. The frontend maps each code to a friendly message."""

    NO_SOURCE = "no_source"
    NO_CLIPS = "no_clips"
    TOO_MANY_CLIPS = "too_many_clips"
    BAD_LENGTH = "bad_length"
    BAD_COUNT = "bad_count"
    BAD_START = "bad_start"
    CLIP_NOT_BEFORE_END = "clip_not_before_end"
    CLIP_OUT_OF_RANGE = "clip_out_of_range"
    BAD_CROP_POSITION = "bad_crop_position"
    VERTICAL_MODE_ON_VERTICAL_SOURCE = "vertical_mode_on_vertical_source"


class SettingsError(Exception):
    """Clip settings that cannot be used; carries a stable code and a technical detail."""

    def __init__(self, code: SettingsErrorCode, detail: str = "") -> None:
        """Store the code and the technical detail."""
        super().__init__(detail or code.value)
        self.code = code
        self.detail = detail


def exact_seconds(value: float) -> float:
    """Seconds rounded to milliseconds; whole numbers stay integers (`30`, not `30.0`)."""
    rounded = round(value * 1000)
    return rounded // 1000 if rounded % 1000 == 0 else rounded / 1000


@dataclass(frozen=True, slots=True)
class ClipRange:
    """One clip: where it starts and ends in the video, in seconds (to the millisecond)."""

    start: float
    end: float

    def __post_init__(self) -> None:
        """Normalize the times, so equal ranges also look the same when written out."""
        object.__setattr__(self, "start", exact_seconds(self.start))
        object.__setattr__(self, "end", exact_seconds(self.end))

    @property
    def length(self) -> float:
        """Clip length in seconds."""
        return exact_seconds(self.end - self.start)

    @property
    def start_ms(self) -> int:
        """Start in milliseconds."""
        return round(self.start * 1000)

    @property
    def end_ms(self) -> int:
        """End in milliseconds."""
        return round(self.end * 1000)

    @property
    def length_ms(self) -> int:
        """Length in milliseconds."""
        return self.end_ms - self.start_ms


@dataclass(frozen=True, slots=True)
class ClipSettings:
    """Everything chosen on the Clip Settings step, tied to one source."""

    source_id: str
    split_mode: SplitMode = SplitMode.AUTO
    length_seconds: int = DEFAULT_LENGTH
    clip_count: int = DEFAULT_COUNT
    start_from: int = 0
    manual_clips: tuple[ClipRange, ...] = ()
    # The picked moments (moments mode), in the order they happen in the video.
    moment_clips: tuple[ClipRange, ...] = ()
    # The id of the moment behind each of `moment_clips`.
    moment_ids: tuple[str, ...] = ()
    output_mode: OutputMode = OutputMode.FIT_BLUR
    crop_position: int = DEFAULT_CROP_POSITION


def whole_seconds(duration: float) -> int:
    """The usable length of a video: its duration rounded down to whole seconds."""
    return max(0, math.floor(duration))


def visible_lengths(total: int) -> tuple[int, ...]:
    """Preset lengths that are shorter than the video; longer ones are hidden."""
    return tuple(length for length in PRESET_LENGTHS if length < total)


def resolve_length(selected: int, total: int) -> int:
    """Make `selected` usable for a video of `total` seconds.

    A hidden preset becomes the longest visible one; a custom length is limited to
    [1, total]. A video shorter than every preset is used as one whole clip.
    """
    if selected in PRESET_LENGTHS:
        visible = visible_lengths(total)
        if selected in visible:
            return selected
        return visible[-1] if visible else max(MIN_CLIP_SECONDS, total)
    return max(MIN_CLIP_SECONDS, min(selected, max(MIN_CLIP_SECONDS, total)))


def available_clip_count(total: int, length: int, start_from: int) -> int:
    """How many clips fit from `start_from` to the end; a shorter last clip counts."""
    remaining = total - start_from
    if remaining <= 0 or length <= 0:
        return 0
    return -(-remaining // length)


def max_clip_count(total: int, length: int, start_from: int) -> int:
    """`available_clip_count`, capped at `MAX_CLIPS`."""
    return min(MAX_CLIPS, available_clip_count(total, length, start_from))


def visible_counts(maximum: int) -> tuple[int, ...]:
    """Preset clip counts that fit (at most `maximum`)."""
    return tuple(count for count in PRESET_COUNTS if count <= maximum)


def resolve_count(selected: int, maximum: int) -> int:
    """Limit a clip count to [1, maximum] (0 when nothing fits)."""
    if maximum < 1:
        return 0
    return max(1, min(selected, maximum))


def split_clips(total: int, length: int, count: int, start_from: int) -> list[ClipRange]:
    """Cut `count` clips of `length` seconds one after another, beginning at `start_from`.

    The last clip is cut short at the end of the video instead of running past it. Fewer
    clips are returned when the video is too short for `count`.
    """
    clips: list[ClipRange] = []
    if length <= 0:
        return clips
    for index in range(max(0, count)):
        start = start_from + index * length
        if start >= total:
            break
        clips.append(ClipRange(start, min(start + length, total)))
    return clips


def last_clip_is_short(clips: list[ClipRange], length: float) -> bool:
    """True when the final clip is shorter than the chosen length (so the person is warned)."""
    return bool(clips) and clips[-1].length < length


def manual_clip_error(start: float, end: float, total: int) -> SettingsErrorCode | None:
    """Check one manual clip; `None` means it is fine."""
    if start < 0 or end > total:
        return SettingsErrorCode.CLIP_OUT_OF_RANGE
    if end - start < MIN_CLIP_SECONDS:
        return SettingsErrorCode.CLIP_NOT_BEFORE_END
    return None


def clips_of(settings: ClipSettings, total: int) -> list[ClipRange]:
    """The clips these settings produce (auto split computed, the other lists as given)."""
    if settings.split_mode is SplitMode.MANUAL:
        return list(settings.manual_clips)
    if settings.split_mode is SplitMode.MOMENTS:
        return list(settings.moment_clips)
    return split_clips(total, settings.length_seconds, settings.clip_count, settings.start_from)


def validate_settings(settings: ClipSettings, total: int, source_is_vertical: bool) -> None:
    """Refuse settings that could not produce good clips.

    Raises:
        SettingsError: with the first problem found.
    """
    if not 0 <= settings.crop_position <= 100:
        raise SettingsError(SettingsErrorCode.BAD_CROP_POSITION, str(settings.crop_position))
    if source_is_vertical and settings.output_mode.is_vertical:
        raise SettingsError(
            SettingsErrorCode.VERTICAL_MODE_ON_VERTICAL_SOURCE, settings.output_mode.value
        )
    if settings.split_mode is SplitMode.MANUAL:
        _validate_manual(settings.manual_clips, total)
    elif settings.split_mode is SplitMode.MOMENTS:
        # Nothing picked yet is fine here, so the mode is remembered while a search runs; a job
        # needs a pick. Moments follow the manual limits; `total + 1` allows a last fraction.
        if settings.moment_clips:
            _validate_manual(settings.moment_clips, total + 1)
    else:
        _validate_auto(settings, total)


def _validate_manual(clips: tuple[ClipRange, ...], total: int) -> None:
    """Manual rules: at least one clip, at most `MAX_CLIPS`, each inside the video."""
    if not clips:
        raise SettingsError(SettingsErrorCode.NO_CLIPS)
    if len(clips) > MAX_CLIPS:
        raise SettingsError(SettingsErrorCode.TOO_MANY_CLIPS, str(len(clips)))
    for clip in clips:
        problem = manual_clip_error(clip.start, clip.end, total)
        if problem:
            raise SettingsError(problem, f"{clip.start}-{clip.end}")


def _validate_auto(settings: ClipSettings, total: int) -> None:
    """Auto rules: a length that fits, a start inside the video, a count that fits."""
    if not MIN_CLIP_SECONDS <= settings.length_seconds <= max(MIN_CLIP_SECONDS, total):
        raise SettingsError(SettingsErrorCode.BAD_LENGTH, str(settings.length_seconds))
    if not 0 <= settings.start_from < max(1, total):
        raise SettingsError(SettingsErrorCode.BAD_START, str(settings.start_from))
    maximum = max_clip_count(total, settings.length_seconds, settings.start_from)
    if not 1 <= settings.clip_count <= maximum:
        raise SettingsError(SettingsErrorCode.BAD_COUNT, str(settings.clip_count))
