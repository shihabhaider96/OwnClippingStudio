"""The part of a frame where text is safe, in pixels (port of `SafeArea.kt`)."""

from __future__ import annotations

from dataclasses import dataclass

# Vertical clips keep the top 10 % free (account name) and the bottom 20 % (buttons, caption).
_VERTICAL_TOP = 0.10
_VERTICAL_BOTTOM = 0.20
_VERTICAL_SIDE = 0.08
# Other shapes only keep a small margin all round.
_OTHER_MARGIN = 0.05


@dataclass(frozen=True, slots=True)
class SafeArea:
    """Edges of the safe rectangle."""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        """Width of the safe area."""
        return self.right - self.left

    @property
    def height(self) -> int:
        """Height of the safe area."""
        return self.bottom - self.top

    @classmethod
    def of(cls, width: int, height: int, is_vertical: bool) -> SafeArea:
        """The safe area of a frame; `is_vertical` is true for 9:16 (or taller) frames."""
        if is_vertical:
            side = int(width * _VERTICAL_SIDE)
            return cls(
                side,
                int(height * _VERTICAL_TOP),
                width - side,
                height - int(height * _VERTICAL_BOTTOM),
            )
        side, edge = int(width * _OTHER_MARGIN), int(height * _OTHER_MARGIN)
        return cls(side, edge, width - side, height - edge)
