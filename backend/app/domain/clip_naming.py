"""File names of finished clips: `<title>_clip<number>.mp4`.

Ported from the Android app's `ClipFileNamer.kt` with the same rules and test cases, plus the extra
rules Windows needs (no trailing dots or spaces, no reserved device names).
"""

from __future__ import annotations

import re

# Used when the source video has no usable name.
FALLBACK_BASE_NAME = "video"
# Keeps file names far below the file system limit, even with multi-byte letters.
MAX_BASE_NAME_LENGTH = 80

_FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
_WHITESPACE = re.compile(r"\s+")
# Windows refuses these names (with or without an extension).
_RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$", re.IGNORECASE)


def base_name(video_name: str, strip_extension: bool = True) -> str:
    """The video name made safe for a file name.

    `strip_extension` drops what follows the last dot (right for a file name such as
    `holiday.mov`; wrong for a video *title* such as "Lecture 3. Intro", so titles pass `False`).
    """
    name = video_name.rsplit(".", 1)[0] if strip_extension and "." in video_name else video_name
    cleaned = _FORBIDDEN.sub("_", name)
    cleaned = _WHITESPACE.sub(" ", cleaned).strip().lstrip(".")
    cleaned = cleaned[:MAX_BASE_NAME_LENGTH].strip().rstrip(". ")
    if _RESERVED.match(cleaned):
        cleaned = f"_{cleaned}"
    return cleaned or FALLBACK_BASE_NAME


def file_name(video_name: str, clip_number: int, strip_extension: bool = True) -> str:
    """Name one clip, e.g. `holiday.mov`, 1 -> `holiday_clip1.mp4`."""
    return f"{base_name(video_name, strip_extension)}_clip{clip_number}.mp4"
