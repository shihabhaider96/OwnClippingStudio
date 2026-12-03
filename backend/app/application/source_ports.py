"""Interfaces (ports) the source use cases need; infrastructure provides the real ones."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from app.domain.source import Source


class MetadataReader(Protocol):
    """Reads a link's metadata without downloading the video."""

    def read(self, url: str) -> dict[str, Any]:
        """Return the site's metadata dictionary (yt-dlp `info` shape).

        Raises:
            SourceError: when the link cannot be read.
        """


@dataclass(frozen=True, slots=True)
class MediaFileInfo:
    """What probing a local file found."""

    duration_seconds: float
    has_video: bool
    width: int | None = None
    height: int | None = None
    has_audio: bool = True
    # Frames per second of the picture, when the file says so.
    frame_rate: float | None = None


class MediaProbe(Protocol):
    """Looks inside a local media file."""

    def probe(self, path: str) -> MediaFileInfo:
        """Return duration and whether the file has a video stream.

        Raises:
            SourceError: when the file cannot be probed.
        """


class SourceRepository(Protocol):
    """Stores the one source of the current session."""

    def save(self, source: Source) -> None:
        """Replace the current source."""

    def current(self) -> Source | None:
        """Return the current source, or `None` when nothing was chosen."""

    def clear(self) -> None:
        """Forget the current source."""


class YtDlpUpdater(Protocol):
    """Updates the yt-dlp package."""

    def update(self) -> str:
        """Install the newest release and return the version that is now installed.

        Raises:
            SourceError: with `UPDATE_FAILED` or `NO_INTERNET`.
        """
