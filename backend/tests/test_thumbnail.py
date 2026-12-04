"""Tests for thumbnails: the chosen moment, the command shape, caching and a real FFmpeg run."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from app.domain.job import ClipStatus
from app.infrastructure.ffmpeg_thumbnail import (
    FfmpegThumbnailMaker,
    build_brightness_command,
    build_thumbnail_command,
    candidate_seconds,
    mean_brightness,
)

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")


def test_the_command_grabs_one_small_frame_at_the_chosen_second() -> None:
    command = build_thumbnail_command(Path("in.mp4"), Path("out.jpg"), 12.5)
    assert command.index("-ss") < command.index("-i")
    assert command[command.index("-ss") + 1] == "12.500"
    assert command[command.index("-frames:v") + 1] == "1"
    assert command[command.index("-vf") + 1] == "scale=270:-2"
    assert command[-1] == "out.jpg"


def test_the_brightness_check_reads_one_tiny_gray_frame() -> None:
    command = build_brightness_command(Path("in.mp4"), 3.0)
    assert command[command.index("-vf") + 1] == "scale=32:-2,format=gray"
    assert command[-3:] == ["-f", "rawvideo", "pipe:1"]


def test_brightness_is_the_average_pixel_value() -> None:
    assert mean_brightness(bytes([0, 0, 0, 0])) == 0
    assert mean_brightness(bytes([0, 100, 200, 100])) == 100
    assert mean_brightness(b"") is None


def test_a_clip_tries_its_middle_first_and_a_source_tries_ten_percent_first() -> None:
    assert candidate_seconds(30.0, 0.5)[0] == 15.0
    assert candidate_seconds(600.0, 0.10)[0] == 60.0


def test_the_other_moments_are_spread_out_unique_and_inside_the_video() -> None:
    moments = candidate_seconds(10.0, 0.5)
    assert moments == [5.0, 2.5, 7.5, 1.0, 9.0]
    assert len(set(candidate_seconds(10.0, 0.25))) == len(candidate_seconds(10.0, 0.25))
    tiny = candidate_seconds(0.05, 0.5)  # a video shorter than a frame never asks past its end
    assert all(0 <= second <= 0.05 for second in tiny)
    assert candidate_seconds(10.0, 1.0)[0] == 9.9  # exactly the end has no frame: stay inside


def test_only_made_clips_count_as_made() -> None:
    assert ClipStatus.DONE.is_made and ClipStatus.DELETED.is_made
    assert not any(
        status.is_made for status in (ClipStatus.QUEUED, ClipStatus.FAILED, ClipStatus.CANCELLED)
    )


def test_a_missing_video_gives_no_picture(tmp_path: Path) -> None:
    maker = FfmpegThumbnailMaker(lambda: tmp_path / "thumbs")
    assert maker.thumbnail("a", tmp_path / "missing.mp4", 10.0) is None


def make_video(path: Path, black_seconds: int, picture_seconds: int) -> Path:
    """A 360x640 video: `black_seconds` of black, then `picture_seconds` of a test picture."""
    parts: list[str] = []
    inputs: list[str] = []
    if black_seconds:
        inputs += ["-f", "lavfi", "-i", f"color=c=black:s=360x640:r=25:d={black_seconds}"]
        parts.append(f"[{len(parts)}:v]")
    if picture_seconds:
        inputs += ["-f", "lavfi", "-i", f"testsrc=size=360x640:rate=25:duration={picture_seconds}"]
        parts.append(f"[{len(parts)}:v]")
    graph = f"{''.join(parts)}concat=n={len(parts)}:v=1:a=0,format=yuv420p[v]"
    subprocess.run(
        ["ffmpeg", "-v", "error", *inputs, "-filter_complex", graph, "-map", "[v]", str(path)],
        check=True,
    )
    return path


@needs_ffmpeg
def test_a_real_picture_is_made_remembered_and_forgotten(tmp_path: Path) -> None:
    video = make_video(tmp_path / "clip.mp4", 0, 3)
    maker = FfmpegThumbnailMaker(lambda: tmp_path / "thumbs")
    picture = maker.thumbnail("job_1", video, 3.0)
    assert picture is not None and picture.read_bytes()[:2] == b"\xff\xd8"  # a JPEG
    modified = picture.stat().st_mtime
    assert maker.thumbnail("job_1", video, 3.0) == picture
    assert picture.stat().st_mtime == modified  # remembered, not made again
    os.utime(video, (modified + 10, modified + 10))  # the clip was made again
    maker.thumbnail("job_1", video, 3.0)
    assert picture.stat().st_mtime > modified
    maker.forget("job_1")
    assert not picture.exists()


@needs_ffmpeg
def test_a_black_moment_is_skipped_for_a_picture_that_is_not_black(tmp_path: Path) -> None:
    video = make_video(tmp_path / "fade.mp4", 4, 4)  # black for the first half
    maker = FfmpegThumbnailMaker(lambda: tmp_path / "thumbs")
    black_first = candidate_seconds(8.0, 0.25)  # 2 s: black
    chosen = maker._pick_moment(video, black_first)
    assert chosen >= 4.0
    assert maker.thumbnail("fade", video, 8.0, 0.25) is not None


@needs_ffmpeg
def test_a_video_that_is_all_black_still_gets_a_picture(tmp_path: Path) -> None:
    video = make_video(tmp_path / "black.mp4", 3, 0)
    maker = FfmpegThumbnailMaker(lambda: tmp_path / "thumbs")
    assert maker._pick_moment(video, candidate_seconds(3.0, 0.5)) == 1.5
    assert maker.thumbnail("black", video, 3.0) is not None
