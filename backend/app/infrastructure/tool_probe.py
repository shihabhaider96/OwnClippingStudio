"""Finds external tools on the PC and asks them for their version."""

from __future__ import annotations

import shutil
import subprocess
from importlib import metadata

from app.domain.tools import ToolStatus, parse_ffmpeg_version

_PROBE_TIMEOUT_SECONDS = 10


def _probe_ffmpeg_family(name: str) -> ToolStatus:
    """Run `<name> -version` for ffmpeg or ffprobe found on PATH."""
    path = shutil.which(name)
    if path is None:
        return ToolStatus(name=name, available=False)
    try:
        result = subprocess.run(
            [path, "-version"],
            capture_output=True,
            text=True,
            timeout=_PROBE_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ToolStatus(name=name, available=False, path=path)
    version = parse_ffmpeg_version(result.stdout)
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
    if name in ("ffmpeg", "ffprobe"):
        return _probe_ffmpeg_family(name)
    return ToolStatus(name=name, available=False)
