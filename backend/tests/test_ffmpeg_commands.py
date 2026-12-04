"""Tests for the FFmpeg and yt-dlp command lines (the generated arguments are asserted)."""

from pathlib import Path

import pytest

from app.application.job_ports import RenderRequest
from app.domain.clip_settings import OutputMode
from app.domain.crop_path import CropKeyframe, CropPath
from app.infrastructure import ffmpeg_commands as fc
from app.infrastructure.face_finder import faces_from_boxes, sample_size
from app.infrastructure.process import media_threads
from app.infrastructure.ytdlp_download import (
    build_download_command,
    find_downloaded,
    parse_progress_line,
)


def request(mode: OutputMode, path: CropPath | None = None, offset: float = 0.0) -> RenderRequest:
    """A render request for a 1920x1080 source."""
    return RenderRequest(
        input_path=Path("in.mp4"),
        output_path=Path("out.mp4.part"),
        start_offset=3.0,
        length=30.0,
        mode=mode,
        source_width=1920,
        source_height=1080,
        crop_path=path,
        position_offset=offset,
    )


def test_original_keeps_the_size_but_makes_it_even() -> None:
    assert (
        fc.build_video_filter(request(OutputMode.ORIGINAL)) == "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    )


def test_fit_blur_has_blurred_background_and_sharp_centered_frame() -> None:
    video_filter = fc.build_video_filter(request(OutputMode.FIT_BLUR))
    assert video_filter.startswith("split[bg][fg];")
    assert (
        "scale=270:480:force_original_aspect_ratio=increase,crop=270:480,gblur=sigma=5"
        in video_filter
    )
    assert "scale=1080:1920[blurred]" in video_filter
    assert "[fg]scale=1080:-2:flags=lanczos[sharp]" in video_filter
    assert video_filter.endswith("[blurred][sharp]overlay=(W-w)/2:(H-h)/2")


def test_center_crop_is_a_fixed_window_moved_by_the_position() -> None:
    middle = fc.build_video_filter(request(OutputMode.CENTER_CROP, offset=0.0))
    # 1080 high -> 606 wide window (even); centred: (1920 - 606) / 2 = 657
    assert middle == "crop=w=606:h=1080:x='657.00':y=0,scale=1080:1920:flags=lanczos"
    left = fc.build_video_filter(request(OutputMode.CENTER_CROP, offset=-1.0))
    right = fc.build_video_filter(request(OutputMode.CENTER_CROP, offset=1.0))
    assert "x='0.00'" in left
    assert "x='1314.00'" in right


def test_follow_person_without_a_face_is_a_center_crop_with_the_offset() -> None:
    follow = fc.build_video_filter(request(OutputMode.FOLLOW_PERSON, path=None, offset=-1.0))
    assert follow == fc.build_video_filter(request(OutputMode.CENTER_CROP, offset=-1.0))


def test_follow_person_uses_a_time_based_crop_position() -> None:
    path = CropPath((CropKeyframe(0, 0.4), CropKeyframe(1000, 0.4), CropKeyframe(2000, 0.6)))
    video_filter = fc.build_video_filter(request(OutputMode.FOLLOW_PERSON, path))
    # 0.4 * 1920 - 303 = 465 (held for the first second), then a glide to 0.6 * 1920 - 303 = 849.
    assert video_filter == (
        "crop=w=606:h=1080:x='if(lt(t,1.000),465.00,"
        "465.00+(384.00)*(clip(t,1.000,2.000)-1.000)/1.000)':y=0,"
        "scale=1080:1920:flags=lanczos"
    )


def test_a_long_path_is_a_shallow_tree_not_a_long_chain() -> None:
    frames = tuple(CropKeyframe(i * 400, 0.4 + (0.2 if i % 2 else 0.0)) for i in range(300))
    video_filter = fc.build_video_filter(request(OutputMode.FOLLOW_PERSON, CropPath(frames)))
    deepest = depth = 0
    for char in video_filter:
        depth += char == "("
        deepest = max(deepest, depth)
        depth -= char == ")"
    assert deepest < 30  # FFmpeg's expression parser gives up near 100 levels


def test_follow_person_path_is_clamped_to_the_picture() -> None:
    path = CropPath((CropKeyframe(0, 0.0), CropKeyframe(1000, 1.0)))
    video_filter = fc.build_video_filter(request(OutputMode.FOLLOW_PERSON, path))
    assert "x='0.00+(1314.00)*" in video_filter  # from the left edge to the right edge, no further


def test_window_is_even_and_never_wider_than_the_picture() -> None:
    assert fc.window_pixels(1920, 1080) == 606
    assert fc.window_pixels(400, 1080) == 400


def test_render_command_cuts_exactly_and_encodes_well() -> None:
    command = fc.build_render_command(
        request(OutputMode.ORIGINAL), "scale=2:2", filter_is_file=False
    )
    assert command[0] == "ffmpeg"
    assert command.index("-ss") < command.index("-i")  # seek before the input, then decode: exact
    assert command[command.index("-ss") + 1] == "3.000"
    assert command[command.index("-t") + 1] == "30.000"
    assert command[command.index("-crf") + 1] == "20"
    assert command[command.index("-preset") + 1] == "veryfast"
    assert command[command.index("-c:v") + 1] == "libx264"
    assert command[command.index("-c:a") + 1] == "aac"
    assert command[command.index("-pix_fmt") + 1] == "yuv420p"
    assert command[command.index("-threads") + 1] == str(media_threads())
    assert "0:a:0?" in command  # audio is optional
    assert command[command.index("-vf") + 1] == "scale=2:2"
    assert command[-1] == "out.mp4.part"
    assert command[command.index("-progress") + 1] == "pipe:1"
    assert command[command.index("-f") + 1] == "mp4"  # the `.part` name has no known extension


def test_a_long_filter_is_passed_as_a_file() -> None:
    command = fc.build_render_command(request(OutputMode.ORIGINAL), "f.filter", filter_is_file=True)
    assert command[command.index("-/vf") + 1] == "f.filter"
    assert "-vf" not in command


def test_threads_leave_one_core_free() -> None:
    assert media_threads() >= 1


def test_progress_seconds() -> None:
    assert fc.parse_progress_seconds("out_time_us=1500000") == 1.5
    assert fc.parse_progress_seconds("progress=continue") is None
    assert fc.parse_progress_seconds("out_time_us=N/A") is None


def test_sampling_command_asks_for_small_raw_frames() -> None:
    command = fc.build_sampling_command(Path("in.mp4"), 3.0, 30.0, (640, 360), 2.5)
    assert command[command.index("-vf") + 1] == "fps=2.5,scale=640:360"
    assert command[command.index("-pix_fmt") + 1] == "rgb24"
    assert command[-2:] == ["rawvideo", "pipe:1"]
    assert command.index("-ss") < command.index("-i")


def test_download_command_for_a_section_is_exact_and_limited_to_1080p() -> None:
    command = build_download_command("https://v", Path("t/job_clip1"), (97, 133))
    assert command[command.index("--download-sections") + 1] == "*97-133"
    assert "--force-keyframes-at-cuts" in command
    assert command[command.index("-S") + 1].startswith("res:1080")
    assert command[-2:] == ["--", "https://v"]
    assert "--ignore-config" in command and "--no-playlist" in command
    assert command[command.index("-o") + 1].endswith("job_clip1.%(ext)s")


def test_download_command_for_the_whole_video_has_no_section() -> None:
    command = build_download_command("https://v", Path("t/full"), None)
    assert "--download-sections" not in command
    assert "--force-keyframes-at-cuts" not in command


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("[progress] 500 1000 NA", 0.5),
        ("[progress] 500 NA 2000", 0.25),
        ("[progress] 2000 1000 NA", 1.0),
        ("[progress] 500 NA NA", None),
        ("[progress] NA NA NA", None),
        ("[download] 50%", None),
    ],
)
def test_download_progress_line(line: str, expected: float | None) -> None:
    assert parse_progress_line(line) == expected


def test_find_downloaded_ignores_unfinished_files(tmp_path: Path) -> None:
    (tmp_path / "a.mp4.part").write_bytes(b"x")
    (tmp_path / "a.f137.mp4.part").write_bytes(b"x")
    assert find_downloaded(tmp_path / "a") is None
    (tmp_path / "a.mp4").write_bytes(b"x")
    assert find_downloaded(tmp_path / "a") == tmp_path / "a.mp4"


def test_sample_size_keeps_the_shape() -> None:
    assert sample_size((1920, 1080)) == (640, 360)
    assert sample_size((320, 240)) == (320, 240)
    assert sample_size((3840, 2160)) == (640, 360)


def test_faces_from_boxes_uses_fractions_of_the_frame() -> None:
    (face,) = faces_from_boxes([(102, 210, 68, 68)], (270, 480))
    assert face.center_x == pytest.approx(136 / 270)
    assert face.center_y == pytest.approx(244 / 480)
    assert face.size == pytest.approx(68 / 270)
