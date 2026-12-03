"""Interfaces (ports) of the Style step."""

from __future__ import annotations

from typing import Protocol

from app.domain.clip_style import ClipStyle


class StyleRepository(Protocol):
    """Stores the style chosen for the current video."""

    def save(self, source_id: str, style: ClipStyle) -> None:
        """Replace the stored style."""

    def current(self, source_id: str) -> ClipStyle | None:
        """The style stored for this video, or `None`."""
