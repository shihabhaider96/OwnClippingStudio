"""How the video is fetched for a job: only the clip sections, or the whole video once.

Pure rules. Sections are faster for a few short clips; when the clips cover a large part of the
video (or there are many of them) one full download is faster than many section downloads.
"""

from __future__ import annotations

import hashlib
import math
from enum import StrEnum
from pathlib import PurePath

from app.domain.clip_settings import ClipRange

# Seconds added before and after a clip so the cut is clean even if the download starts early.
PADDING_SECONDS = 3
# When the padded clips cover more than this share of the video, download it once.
FULL_DOWNLOAD_COVERAGE = 0.4
# More clips than this also means one full download.
FULL_DOWNLOAD_CLIP_COUNT = 15
# What yt-dlp's unfinished files end with.
_UNFINISHED_SUFFIXES = (".part", ".ytdl", ".temp")


class DownloadMode(StrEnum):
    """Where the pictures of the clips come from."""

    LOCAL_FILE = "local_file"
    SECTIONS = "sections"
    FULL = "full"
    CACHED = "cached"


def padded_range(clip: ClipRange, total: int) -> tuple[int, int]:
    """The section to download for `clip`: the clip plus padding, kept inside [0, total]."""
    start = max(0, math.floor(clip.start) - PADDING_SECONDS)
    return start, min(total, math.ceil(clip.end) + PADDING_SECONDS)


def covered_seconds(clips: list[ClipRange], total: int) -> int:
    """How many seconds of the video the padded clips cover together (overlaps count once)."""
    spans = sorted(padded_range(clip, total) for clip in clips)
    covered = 0
    current_start, current_end = 0, 0
    for start, end in spans:
        if start > current_end:
            covered += current_end - current_start
            current_start, current_end = start, end
        else:
            current_end = max(current_end, end)
    return covered + current_end - current_start


def choose_download_mode(
    clips: list[ClipRange],
    total: int,
    *,
    is_local_file: bool,
    keep_downloads: bool,
    cached: bool,
) -> DownloadMode:
    """Decide how to get the pictures.

    A local file is read in place. A cached full download is reused. "Keep downloaded videos"
    forces one full download (otherwise there would be nothing to keep). Else the share of the
    video the clips cover, or the clip count, decides.
    """
    if is_local_file:
        return DownloadMode.LOCAL_FILE
    if cached:
        return DownloadMode.CACHED
    if keep_downloads:
        return DownloadMode.FULL
    coverage = covered_seconds(clips, total) / total if total > 0 else 1.0
    if coverage > FULL_DOWNLOAD_COVERAGE or len(clips) > FULL_DOWNLOAD_CLIP_COUNT:
        return DownloadMode.FULL
    return DownloadMode.SECTIONS


def cache_key(youtube_video_id: str | None, url: str) -> str:
    """A file-name-safe key of a video, so a kept download can be found again later."""
    if youtube_video_id:
        return f"youtube_{youtube_video_id}"
    return "url_" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]


def is_finished_download(file_name: str, stem: str) -> bool:
    """True when `file_name` is exactly `<stem>.<extension>` of a complete download.

    An interrupted yt-dlp leaves pieces such as `<stem>.f137.mp4` (pictures without sound),
    `<stem>.temp.mp4` or `<stem>.mp4.part`; none of them may be used as the video.
    """
    name = PurePath(file_name)
    return name.stem == stem and name.suffix not in _UNFINISHED_SUFFIXES
