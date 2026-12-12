"""Interfaces (ports) of the Shorts thumbnails."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.application.job_ports import CancelToken, RenderRequest
from app.domain.job import ClipJob, Job
from app.domain.thumbnail import FrameStats, Region, TextLayout, ThumbnailRecord


@dataclass(frozen=True, slots=True)
class FrameSource:
    """Where the pictures of a clip come from: the same request fields that frame the clip.

    Only input, start, length, mode, size, crop path and position are read.
    """

    request: RenderRequest


class FrameAnalyzer(Protocol):
    """Looks through a clip and cuts out frames."""

    def sample(self, source: FrameSource, cancel: CancelToken) -> list[FrameStats]:
        """Measure frames spread over the clip."""

    def extract(self, source: FrameSource, time: float, target: Path) -> None:
        """Write the full size picture at `time` seconds of the clip."""


class ThumbnailRenderer(Protocol):
    """Draws the words on a frame."""

    def render(
        self,
        frame: Path,
        window: Region | None,
        layout: TextLayout,
        words: list[str],
        highlight: int | None,
        target: Path,
    ) -> None:
        """Write the finished JPEG."""


class ThumbnailRepository(Protocol):
    """Stores the thumbnail of every clip."""

    def get(self, clip_id: str) -> ThumbnailRecord | None:
        """The record of a clip, or `None`."""

    def save(self, record: ThumbnailRecord) -> None:
        """Store the record."""

    def delete(self, clip_id: str) -> None:
        """Forget the record."""


# Told about a finished clip while its source media is still there.
ClipThumbnailer = Callable[[Job, ClipJob, FrameSource, Path, CancelToken], None]
