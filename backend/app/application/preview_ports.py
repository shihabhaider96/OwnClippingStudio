"""Interfaces (ports) for the still preview of the output format."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.domain.clip_settings import ClipSettings


@dataclass(frozen=True, slots=True)
class StreamLocation:
    """Where ffmpeg can read the picture: a file path or a direct stream URL."""

    location: str
    headers: dict[str, str] = field(default_factory=dict)


class ClipSettingsRepository(Protocol):
    """Stores the clip settings of the session."""

    def save(self, settings: ClipSettings) -> None:
        """Replace the stored settings."""

    def current(self) -> ClipSettings | None:
        """Return the stored settings, or `None`."""

    def clear(self) -> None:
        """Forget the stored settings."""


class StreamResolver(Protocol):
    """Finds a direct media URL of a link, without downloading anything."""

    def resolve(self, url: str) -> StreamLocation:
        """Return a URL ffmpeg can read.

        Raises:
            SourceError: when the link cannot be read.
        """


class FrameGrabber(Protocol):
    """Takes one picture out of a video with ffmpeg."""

    def grab(self, source: StreamLocation, seconds: float, video_filter: str) -> bytes:
        """Return one JPEG frame at `seconds`, passed through `video_filter`.

        Raises:
            PreviewError: when ffmpeg cannot produce the picture.
        """
