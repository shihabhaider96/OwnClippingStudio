"""Pure rules about external tools (ffmpeg, ffprobe, yt-dlp, Deno). No process or HTTP code."""

from __future__ import annotations

import re
from dataclasses import dataclass

_FFMPEG_VERSION = re.compile(r"^\s*(?:ffmpeg|ffprobe) version\s+(\S+)", re.IGNORECASE)


_DENO_VERSION = re.compile(r"^\s*deno\s+(\S+)", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ToolStatus:
    """Availability of one external tool: whether it can run, and which version it reports."""

    name: str
    available: bool
    version: str | None = None
    path: str | None = None


def parse_ffmpeg_version(output: str) -> str | None:
    """Extract the version token from the first line of `ffmpeg -version` / `ffprobe -version`.

    Builds report things like "7.1-essentials_build-www.gyan.dev" or "N-117000-gabc"; we keep
    the token as printed because it is only shown to the user, never compared.
    """
    return _version_in_first_line(output, _FFMPEG_VERSION)


def parse_deno_version(output: str) -> str | None:
    """Extract the version from the first line of `deno --version` ("deno 2.9.8 (...)")."""
    return _version_in_first_line(output, _DENO_VERSION)


def _version_in_first_line(output: str, pattern: re.Pattern[str]) -> str | None:
    """The version `pattern` captures at the start of the first line, or `None`."""
    first_line = output.strip().splitlines()[0] if output.strip() else ""
    match = pattern.match(first_line)
    return match.group(1) if match else None
