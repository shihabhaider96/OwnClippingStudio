"""Small pictures of videos, made with FFmpeg frame grabs and remembered on disk.

The frame is chosen, not fixed: the first moment is tried first and, when that frame is almost
black (a fade-in, a title on black), other moments are tried so a card never shows a black box.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

from app.infrastructure.process import creation_flags, media_threads

logger = logging.getLogger(__name__)

# Width of the picture; enough for a card and cheap to send.
_WIDTH = 270
_TIMEOUT_SECONDS = 30
# Moments tried after the preferred one, as fractions of the video length.
_FALLBACK_FRACTIONS = (0.5, 0.25, 0.75, 0.1, 0.9)
# A frame whose average brightness (0-255) is below this counts as almost black.
_BLACK_LEVEL = 20.0
# Frames used for the brightness check are tiny: this many pixels wide.
_CHECK_WIDTH = 32


def candidate_seconds(duration: float, first_fraction: float) -> list[float]:
    """The moments to try, best first: `first_fraction` of the video, then spread-out ones.

    Every moment stays inside the video (a frame exactly at the end often does not exist).
    """
    last = max(duration - 0.1, 0.0)
    moments: list[float] = []
    for fraction in (first_fraction, *_FALLBACK_FRACTIONS):
        second = round(min(max(duration * fraction, 0.0), last), 3)
        if second not in moments:
            moments.append(second)
    return moments


def build_thumbnail_command(video: Path, target: Path, second: float) -> list[str]:
    """The FFmpeg command for one JPEG frame at `second` (`-ss` before `-i` seeks quickly)."""
    return [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-threads", str(media_threads()), "-ss", f"{second:.3f}", "-i", str(video),
        "-frames:v", "1", "-vf", f"scale={_WIDTH}:-2", "-q:v", "4", str(target),
    ]  # fmt: skip


def build_brightness_command(video: Path, second: float) -> list[str]:
    """The FFmpeg command that writes one tiny gray frame (raw bytes) to the output pipe."""
    return [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
        "-threads", str(media_threads()), "-ss", f"{second:.3f}", "-i", str(video),
        "-frames:v", "1", "-vf", f"scale={_CHECK_WIDTH}:-2,format=gray",
        "-f", "rawvideo", "pipe:1",
    ]  # fmt: skip


def mean_brightness(gray_bytes: bytes) -> float | None:
    """Average of raw gray pixels (0 black .. 255 white), or `None` for an empty picture."""
    return sum(gray_bytes) / len(gray_bytes) if gray_bytes else None


class FfmpegThumbnailMaker:
    """Makes a picture per video the first time it is asked for and then reuses the file."""

    def __init__(self, folder: Callable[[], Path]) -> None:
        """Remember where the pictures are kept (that folder can move)."""
        self._folder = folder

    def thumbnail(
        self, key: str, video: Path, duration: float, first_fraction: float = 0.5
    ) -> Path | None:
        """Return the picture of `video`, or `None` when it cannot be made.

        Args:
            key: name of the remembered picture.
            video: the video file.
            duration: length of the video in seconds (decides which moments are tried).
            first_fraction: the preferred moment, as a share of the length (0.1 = 10%).

        A picture older than the video is made again, so a clip that was made again never
        shows the old picture.
        """
        folder = self._folder()
        target = folder / f"{key}.jpg"
        try:
            if target.is_file() and target.stat().st_mtime >= video.stat().st_mtime:
                return target
            folder.mkdir(parents=True, exist_ok=True)
            second = self._pick_moment(video, candidate_seconds(duration, first_fraction))
            partial = target.with_suffix(".part.jpg")
            result = subprocess.run(
                build_thumbnail_command(video, partial, second),
                capture_output=True,
                timeout=_TIMEOUT_SECONDS,
                check=False,
                creationflags=creation_flags(),
            )
            if result.returncode != 0 or not partial.is_file():
                message = result.stderr.decode("utf-8", "replace")
                logger.warning("No thumbnail for %s: %s", video, message)
                partial.unlink(missing_ok=True)
                return None
            partial.replace(target)
        except (OSError, subprocess.TimeoutExpired):
            logger.warning("No thumbnail for %s", video, exc_info=True)
            return None
        return target

    def forget(self, key: str) -> None:
        """Delete the remembered picture."""
        (self._folder() / f"{key}.jpg").unlink(missing_ok=True)

    def _pick_moment(self, video: Path, moments: list[float]) -> float:
        """The first moment whose frame is not almost black; else the brightest one found."""
        best_second, best_level = moments[0], -1.0
        for second in moments:
            level = self._brightness(video, second)
            if level is None:
                continue
            if level >= _BLACK_LEVEL:
                return second
            if level > best_level:
                best_second, best_level = second, level
        return best_second

    @staticmethod
    def _brightness(video: Path, second: float) -> float | None:
        """Average brightness of the frame at `second`, or `None` when it cannot be read."""
        result = subprocess.run(
            build_brightness_command(video, second),
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
            check=False,
            creationflags=creation_flags(),
        )
        return mean_brightness(result.stdout) if result.returncode == 0 else None
