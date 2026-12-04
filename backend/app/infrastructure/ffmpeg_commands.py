"""FFmpeg command lines for cutting and framing a clip (pure: nothing is run here)."""

from __future__ import annotations

import re
from pathlib import Path

from app.application.job_ports import RenderRequest
from app.domain.clip_settings import OutputMode
from app.domain.crop_path import CropPath, simplify_path
from app.domain.vertical_framing import (
    ASPECT_RATIO,
    BLUR_SIGMA,
    OUTPUT_HEIGHT,
    OUTPUT_WIDTH,
    fixed_crop_center,
)
from app.infrastructure.process import media_threads

CRF = 20
PRESET = "veryfast"
DRAFT_CRF = 28
DRAFT_PRESET = "ultrafast"
AUDIO_BITRATE = "160k"
# Encoding on an NVIDIA card (NVENC). `-cq` is its counterpart of CRF; `-b:v 0` leaves the size to
# that quality. Spatial AQ moves bits to flat areas, where hardware encoders otherwise band.
NVENC_ARGUMENTS = (
    *("-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-profile:v", "high"),
    *("-rc", "vbr", "-cq", "22", "-b:v", "0", "-spatial-aq", "1"),
)
# The blurred background is made small and enlarged again: a blur hides the lost detail anyway,
# and this is about 15 times cheaper than blurring a full 1080x1920 picture.
_BLUR_DOWNSCALE = 4
# A filter longer than this goes into a file, to stay far below the Windows command-line limit.
FILTER_FILE_THRESHOLD = 6000

_OUT_TIME = re.compile(r"^out_time_us=(\d+)$")
_MICROSECONDS = 1_000_000
_COMMAND_START = ("ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y")


def _command_start() -> list[str]:
    """The common first arguments, with the filters limited to the same threads as the encoder."""
    threads = str(media_threads())
    return [*_COMMAND_START, "-filter_threads", threads, "-filter_complex_threads", threads]


def _input_threads() -> list[str]:
    """Limits the decoder; must stand before `-i`."""
    return ["-threads", str(media_threads())]


def window_pixels(width: int, height: int) -> int:
    """Width in pixels of the 9:16 crop window (even, never wider than the picture)."""
    wanted = int(height * ASPECT_RATIO) // 2 * 2
    return max(2, min(width, wanted))


def _segment(start: tuple[float, float], end: tuple[float, float]) -> str:
    """The window position (pixels) on the straight line between two keyframes.

    `clip(t, ...)` keeps it at the end points outside the segment, so the first and last segments
    also cover the time before the first and after the last keyframe.
    """
    (t0, x0), (t1, x1) = start, end
    if x0 == x1:
        return f"{x0:.2f}"
    return f"{x0:.2f}+({x1 - x0:.2f})*(clip(t,{t0:.3f},{t1:.3f})-{t0:.3f})/{t1 - t0:.3f}"


def _tree(points: list[tuple[float, float]], low: int, high: int) -> str:
    """Pick the segment between points[low] and points[high] with nested `if`s.

    A balanced tree is only about log2(n) deep; one long chain of `+` or `if` would be nested as
    deep as there are keyframes, and FFmpeg's expression parser refuses that beyond ~100 levels.
    """
    if high - low == 1:
        return _segment(points[low], points[high])
    middle = (low + high) // 2
    return (
        f"if(lt(t,{points[middle][0]:.3f}),{_tree(points, low, middle)},"
        f"{_tree(points, middle, high)})"
    )


def _x_expression(path: CropPath, width: int, window: int) -> str:
    """A time-based `x` for the crop: straight lines between the (simplified) keyframes.

    `t` is seconds since the clip start. Keyframes are the camera centres turned into the
    window's left edge in pixels, kept inside the picture.
    """
    maximum = width - window
    points = [
        (frame.time_ms / 1000, min(max(frame.center * width - window / 2, 0.0), maximum))
        for frame in simplify_path(path).keyframes
    ]
    if len(points) == 1:
        return f"{points[0][1]:.2f}"
    return _tree(points, 0, len(points) - 1)


def build_video_filter(request: RenderRequest) -> str:
    """The filter that frames the clip as the chosen output mode asks."""
    width, height = request.source_width, request.source_height
    if request.mode is OutputMode.ORIGINAL:
        if request.output_size is None:
            return "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        return f"scale={request.output_size[0]}:{request.output_size[1]}"
    out_w, out_h = request.output_size or (OUTPUT_WIDTH, OUTPUT_HEIGHT)
    if request.mode is OutputMode.FIT_BLUR:
        small_w, small_h = out_w // _BLUR_DOWNSCALE, out_h // _BLUR_DOWNSCALE
        sigma = BLUR_SIGMA / _BLUR_DOWNSCALE * out_w / OUTPUT_WIDTH
        return (
            "split[bg][fg];"
            f"[bg]scale={small_w}:{small_h}:force_original_aspect_ratio=increase,"
            f"crop={small_w}:{small_h},gblur=sigma={sigma:g},"
            f"scale={out_w}:{out_h}[blurred];"
            f"[fg]scale={out_w}:-2:flags=lanczos[sharp];"
            "[blurred][sharp]overlay=(W-w)/2:(H-h)/2"
        )
    window = window_pixels(width, height)
    if request.crop_path is not None:
        x = _x_expression(request.crop_path, width, window)
    else:
        fraction = window / width
        center = fixed_crop_center(fraction, request.position_offset)
        x = f"{min(max(center * width - window / 2, 0.0), width - window):.2f}"
    return f"crop=w={window}:h={height}:x='{x}':y=0,scale={out_w}:{out_h}:flags=lanczos"


def build_render_command(
    request: RenderRequest, filter_arg: str, *, filter_is_file: bool, on_gpu: bool = False
) -> list[str]:
    """The FFmpeg command of a clip without a style.

    `-ss` before `-i` seeks to the start and decodes from there, so the cut is exact; the filter is
    passed inline, or as a file (`-/vf`, FFmpeg 7+) when it is very long.
    """
    return [
        *_command_start(),
        *_input_threads(),
        *["-ss", f"{request.start_offset:.3f}", "-i", str(request.input_path)],
        *["-t", f"{request.length:.3f}"],
        *["-/vf" if filter_is_file else "-vf", filter_arg],
        *["-map", "0:v:0", "-map", "0:a:0?"],
        *encode_arguments(request, on_gpu),
    ]


def build_styled_command(
    request: RenderRequest,
    graph_arg: str,
    *,
    graph_is_file: bool,
    audio_label: str | None,
    on_gpu: bool = False,
) -> list[str]:
    """The FFmpeg command of a styled clip, whose filter graph ends in `[outv]`.

    The clip is cut on the input side (`-t` before `-i`), because the cards make the output
    longer than the clip. `audio_label` names the graph's sound; `None` keeps the clip's own.
    A cold open is a first input of its own; the clip then is the second.
    """
    opening: list[str] = []
    length = request.length
    if request.cold_open is not None:
        cold = request.cold_open
        length -= cold.length
        opening = [
            *_input_threads(),
            *["-ss", f"{cold.start_offset:.3f}", "-t", f"{cold.length:.3f}"],
            *["-i", str(cold.path)],
        ]
    return [
        *_command_start(),
        *opening,
        *_input_threads(),
        *["-ss", f"{request.start_offset:.3f}", "-t", f"{length:.3f}"],
        *["-i", str(request.input_path)],
        *["-/filter_complex" if graph_is_file else "-filter_complex", graph_arg],
        *["-map", "[outv]", "-map", audio_label or "0:a:0?"],
        *encode_arguments(request, on_gpu),
    ]


def video_arguments(request: RenderRequest, on_gpu: bool) -> list[str]:
    """The video encoder: the graphics card when asked, libx264 on the processor otherwise."""
    if on_gpu:
        return [*NVENC_ARGUMENTS, "-pix_fmt", "yuv420p"]
    preset, crf = (DRAFT_PRESET, DRAFT_CRF) if request.draft else (PRESET, CRF)
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p"]


def encode_arguments(request: RenderRequest, on_gpu: bool = False) -> list[str]:
    """Video and audio encoding, progress reporting and the output file."""
    return [
        *video_arguments(request, on_gpu),
        *["-c:a", "aac", "-b:a", AUDIO_BITRATE],
        *["-movflags", "+faststart", "-threads", str(media_threads())],
        *["-f", "mp4", "-progress", "pipe:1", "-nostats", str(request.output_path)],
    ]


def parse_progress_seconds(line: str) -> float | None:
    """Seconds of output written so far, from FFmpeg's `-progress` line `out_time_us=...`."""
    match = _OUT_TIME.match(line.strip())
    return int(match.group(1)) / _MICROSECONDS if match else None


def build_sampling_command(
    media: Path, start_offset: float, length: float, size: tuple[int, int], fps: float
) -> list[str]:
    """FFmpeg command that writes small raw RGB frames (`fps` per second) to stdout."""
    return [
        "ffmpeg",
        *["-hide_banner", "-loglevel", "error", "-nostdin"],
        *_input_threads(),
        *["-ss", f"{start_offset:.3f}", "-i", str(media), "-t", f"{length:.3f}"],
        *["-vf", f"fps={fps:g},scale={size[0]}:{size[1]}", "-pix_fmt", "rgb24"],
        *["-f", "rawvideo", "pipe:1"],
    ]
