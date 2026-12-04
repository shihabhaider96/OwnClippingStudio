"""Estimate the disk space a job needs, so it can be refused before it starts.

The numbers are deliberately rough and a little generous: a wrong "it fits" costs a failed job,
a wrong "it does not fit" only costs a clearer message.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.clip_settings import ClipRange
from app.domain.download_plan import DownloadMode, padded_range

# Typical size of a downloaded video (video + audio), in bytes per second, by picture height.
_DOWNLOAD_BYTES_PER_SECOND = ((360, 125_000), (480, 190_000), (720, 375_000), (1080, 750_000))
# Used when the height is unknown: assume the largest we download (1080p).
_DEFAULT_DOWNLOAD_BYTES_PER_SECOND = 750_000
# Output at 1080x1920, CRF 20, preset veryfast: about 10 megabit per second at the very most.
OUTPUT_BYTES_PER_SECOND = 1_250_000
# Extra room on top of the estimate.
SAFETY_FACTOR = 1.15
# Free space that must remain after the job, so the PC itself keeps working.
RESERVE_BYTES = 1024**3


# How Windows, FFmpeg, yt-dlp and SQLite say that a drive is full.
_FULL_DISK_PHRASES = (
    "no space left on device",
    "not enough space on the disk",
    "errno 28",
    "database or disk is full",
)


def says_disk_full(message: str) -> bool:
    """True when an error message of a tool means that the drive has no room left."""
    lowered = message.lower()
    return any(phrase in lowered for phrase in _FULL_DISK_PHRASES)


@dataclass(frozen=True, slots=True)
class DiskEstimate:
    """How much room a job needs: the temporary download (at its peak) and the finished clips."""

    download_bytes: int
    output_bytes: int


def download_bytes_per_second(height: int | None) -> int:
    """Estimated size of one second of the downloaded video at the best height up to 1080p."""
    if not height:
        return _DEFAULT_DOWNLOAD_BYTES_PER_SECOND
    for limit, rate in _DOWNLOAD_BYTES_PER_SECOND:
        if height <= limit:
            return rate
    return _DOWNLOAD_BYTES_PER_SECOND[-1][1]


def estimate_job(
    clips: list[ClipRange], total: int, mode: DownloadMode, height: int | None
) -> DiskEstimate:
    """Estimate the space for `clips` of a video that is `total` seconds long.

    Section downloads are deleted after each clip, so only the biggest section counts at once.
    A full download is needed all at once; a cached one needs nothing new.
    """
    rate = download_bytes_per_second(height)
    if mode is DownloadMode.FULL:
        download = total * rate
    elif mode is DownloadMode.SECTIONS:
        longest = max(
            (end - start for start, end in (padded_range(c, total) for c in clips)), default=0
        )
        download = longest * rate
    else:
        download = 0
    output = int(sum(clip.length for clip in clips) * OUTPUT_BYTES_PER_SECOND)
    return DiskEstimate(download_bytes=download, output_bytes=output)


def required_bytes(estimate: DiskEstimate, *, same_drive: bool) -> tuple[int, int]:
    """Bytes needed on (the download drive, the output drive), including the safety margin.

    When both folders are on one drive the clips also need room there, plus the reserve.
    """
    download = int(estimate.download_bytes * SAFETY_FACTOR)
    output = int(estimate.output_bytes * SAFETY_FACTOR)
    if same_drive:
        return download + output + RESERVE_BYTES, 0
    return download + RESERVE_BYTES, output + RESERVE_BYTES


def find_shortage(
    estimate: DiskEstimate, *, free_download: int, free_output: int, same_drive: bool
) -> tuple[int, int] | None:
    """Check the estimate against the free space.

    Returns `(needed_bytes, free_bytes)` of the first drive that is too full, or `None` when the
    job fits.
    """
    need_download, need_output = required_bytes(estimate, same_drive=same_drive)
    if free_download < need_download:
        return need_download, free_download
    if need_output and free_output < need_output:
        return need_output, free_output
    return None
