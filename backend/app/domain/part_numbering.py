"""The numbers of the "Part 2 teaser" outro of one clip (port of `PartNumbering.kt`)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PartNumbering:
    """Number of this clip (from 1) and how many clips there are."""

    current: int
    total: int

    @property
    def next(self) -> int | None:
        """The next part, or `None` for the last clip, which has none to announce."""
        return self.current + 1 if self.current < self.total else None

    @classmethod
    def of(cls, clip_number: int, total_parts: int) -> PartNumbering:
        """Numbers for a clip, using the original numbering so a retry keeps them.

        The number is at least 1 and the total never below it.
        """
        return cls(max(clip_number, 1), max(total_parts, clip_number, 1))
