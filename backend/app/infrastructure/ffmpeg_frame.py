"""ffmpeg wrapper that takes one picture out of a file or a stream URL."""

from __future__ import annotations

import subprocess

from app.application.clip_settings_use_cases import PreviewError
from app.application.preview_ports import StreamLocation
from app.infrastructure.process import creation_flags, media_threads

_TIMEOUT_SECONDS = 60


def build_frame_command(source: StreamLocation, seconds: float, video_filter: str) -> list[str]:
    """The ffmpeg command for ONE frame. `-ss` before `-i` seeks without reading the video."""
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin"]
    if source.headers:
        header_text = "".join(f"{key}: {value}\r\n" for key, value in source.headers.items())
        command += ["-headers", header_text]
    command += ["-threads", str(media_threads()), "-ss", f"{seconds:.3f}", "-i", source.location]
    command += ["-frames:v", "1", "-vf", video_filter]
    command += ["-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "4", "pipe:1"]
    return command


class FfmpegFrameGrabber:
    """Grabs a single JPEG frame; only the bytes ffmpeg needs for that frame are read."""

    def grab(self, source: StreamLocation, seconds: float, video_filter: str) -> bytes:
        """Return one JPEG frame at `seconds`, passed through `video_filter`.

        Raises:
            PreviewError: when ffmpeg is missing, times out or produces no picture.
        """
        command = build_frame_command(source, seconds, video_filter)
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                timeout=_TIMEOUT_SECONDS,
                check=False,
                creationflags=creation_flags(),
            )
        except FileNotFoundError as error:
            raise PreviewError("ffmpeg was not found on PATH.") from error
        except subprocess.TimeoutExpired as error:
            raise PreviewError("ffmpeg timed out.") from error
        if result.returncode != 0 or not result.stdout:
            message = result.stderr.decode("utf-8", errors="replace").strip()
            raise PreviewError(message or "ffmpeg produced no picture.")
        return result.stdout
