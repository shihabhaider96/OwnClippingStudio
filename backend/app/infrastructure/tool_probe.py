"""Finds external tools on the PC and asks them for their version."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from importlib import metadata

from app.domain.tools import ToolStatus, parse_deno_version, parse_ffmpeg_version
from app.infrastructure.process import creation_flags

_PROBE_TIMEOUT_SECONDS = 10

# The command line tools: how to ask for the version and how to read the answer.
_COMMANDS: dict[str, tuple[str, Callable[[str], str | None]]] = {
    "ffmpeg": ("-version", parse_ffmpeg_version),
    "ffprobe": ("-version", parse_ffmpeg_version),
    "deno": ("--version", parse_deno_version),
}


def _probe_command(name: str) -> ToolStatus:
    """Ask a program found on PATH for its version."""
    path = shutil.which(name)
    if path is None:
        return ToolStatus(name=name, available=False)
    argument, parse = _COMMANDS[name]
    try:
        result = subprocess.run(
            [path, argument],
            capture_output=True,
            text=True,
            timeout=_PROBE_TIMEOUT_SECONDS,
            check=False,
            creationflags=creation_flags(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return ToolStatus(name=name, available=False, path=path)
    version = parse(result.stdout)
    return ToolStatus(name=name, available=version is not None, version=version, path=path)


def _probe_yt_dlp() -> ToolStatus:
    """Report the installed yt-dlp Python package (the app uses it as a library, not a CLI)."""
    try:
        version = metadata.version("yt-dlp")
    except metadata.PackageNotFoundError:
        return ToolStatus(name="yt-dlp", available=False)
    return ToolStatus(name="yt-dlp", available=True, version=version)


def probe_tool(name: str) -> ToolStatus:
    """Return the status of one tool by name; unknown names are reported as unavailable."""
    if name == "yt-dlp":
        return _probe_yt_dlp()
    if name in _COMMANDS:
        return _probe_command(name)
    return ToolStatus(name=name, available=False)
