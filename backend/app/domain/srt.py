"""Writes caption lines as a SubRip (.srt) file (port of `SrtWriter.kt`)."""

from __future__ import annotations

from collections.abc import Sequence

from app.domain.captions import CaptionLine


def srt_time(ms: int) -> str:
    """A time as `HH:MM:SS,mmm`."""
    safe = max(ms, 0)
    hours, rest = divmod(safe, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, millis = divmod(rest, 1_000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def write_srt(lines: Sequence[CaptionLine], offset_ms: int = 0) -> str:
    """The file text; empty for no lines.

    `offset_ms` is added to every time: the length of a card before the clip, so the file matches
    the saved video.
    """
    return "\n".join(
        f"{number}\n{srt_time(line.start_ms + offset_ms)} --> "
        f"{srt_time(line.end_ms + offset_ms)}\n{line.text}\n"
        for number, line in enumerate(lines, start=1)
    )
