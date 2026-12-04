"""Use case: report which external tools are available on this PC."""

from __future__ import annotations

from collections.abc import Callable

from app.domain.tools import ToolStatus

# Deno is the JavaScript runtime yt-dlp needs to read YouTube.
TOOL_NAMES = ("ffmpeg", "ffprobe", "yt-dlp", "deno")

ToolProbe = Callable[[str], ToolStatus]


def check_tools(probe: ToolProbe) -> list[ToolStatus]:
    """Probe every required tool once, in a stable order.

    The probe is injected so this use case stays free of subprocess code and is easy to test.
    """
    return [probe(name) for name in TOOL_NAMES]
