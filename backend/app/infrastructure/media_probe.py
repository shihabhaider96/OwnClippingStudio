"""ffprobe wrapper that reads duration and streams of a local file."""

from __future__ import annotations

import json
import subprocess
from typing import Any

from app.application.source_ports import MediaFileInfo
from app.domain.source import SourceError, SourceErrorCode
from app.infrastructure.process import creation_flags

_PROBE_TIMEOUT_SECONDS = 30


class FfprobeMediaProbe:
    """Looks inside a media file with `ffprobe` (found on PATH, see scripts/check-tools.ps1)."""

    def probe(self, path: str) -> MediaFileInfo:
        """Return the duration and whether the file has a real video stream.

        Cover art (an `attached_pic` stream in an mp3, for example) does not count as video.

        Raises:
            SourceError: `NOT_A_VIDEO` when ffprobe cannot read the file, `UNKNOWN` when ffprobe
                itself is missing.
        """
        command = [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            "--",
            path,
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=_PROBE_TIMEOUT_SECONDS,
                check=False,
                # Its own hidden console: Ctrl+C on the app's window must not kill it, or a
                # running job would fail instead of resuming at the next start.
                creationflags=creation_flags(),
            )
        except FileNotFoundError as error:
            raise SourceError(SourceErrorCode.UNKNOWN, "ffprobe was not found on PATH.") from error
        except subprocess.TimeoutExpired as error:
            raise SourceError(SourceErrorCode.NOT_A_VIDEO, "ffprobe timed out.") from error
        if result.returncode != 0:
            raise SourceError(SourceErrorCode.NOT_A_VIDEO, result.stderr.strip())
        return parse_probe_output(result.stdout)


def parse_probe_output(output: str) -> MediaFileInfo:
    """Turn ffprobe's JSON output into `MediaFileInfo` (separate so tests can feed it)."""
    try:
        data: dict[str, Any] = json.loads(output)
    except json.JSONDecodeError as error:
        raise SourceError(SourceErrorCode.NOT_A_VIDEO, "ffprobe output was not JSON.") from error
    raw_duration = data.get("format", {}).get("duration")
    try:
        duration = float(raw_duration)
    except (TypeError, ValueError):
        duration = 0.0
    video = next(
        (
            stream
            for stream in data.get("streams", [])
            if stream.get("codec_type") == "video"
            and not stream.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    if video is None:
        return MediaFileInfo(duration_seconds=duration, has_video=False)
    width, height = _display_size(video)
    return MediaFileInfo(
        duration_seconds=duration,
        has_video=True,
        width=width,
        height=height,
        has_audio=any(s.get("codec_type") == "audio" for s in data.get("streams", [])),
        frame_rate=_frame_rate(video),
    )


def _frame_rate(stream: dict[str, Any]) -> float | None:
    """Average frames per second from ffprobe's fraction (for example `30000/1001`)."""
    numerator, _, denominator = str(stream.get("avg_frame_rate", "")).partition("/")
    try:
        rate = float(numerator) / float(denominator or 1)
    except (ValueError, ZeroDivisionError):
        return None
    return rate if rate > 0 else None


def _display_size(stream: dict[str, Any]) -> tuple[int | None, int | None]:
    """Width and height as a person sees them: phones store sideways video with a rotation flag."""
    width, height = stream.get("width"), stream.get("height")
    if not isinstance(width, int) or not isinstance(height, int) or not width or not height:
        return None, None
    rotations = [stream.get("tags", {}).get("rotate")] + [
        side.get("rotation") for side in stream.get("side_data_list", [])
    ]
    for value in rotations:
        try:
            turned = abs(int(float(value))) % 180 == 90
        except (TypeError, ValueError):
            continue
        if turned:
            return height, width
    return width, height
