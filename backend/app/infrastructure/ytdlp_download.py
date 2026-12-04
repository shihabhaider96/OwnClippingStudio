"""Downloads video with yt-dlp (run as a program, so it can be cancelled and below normal priority).

Only what is asked for is downloaded: a clip's section, or the whole video once when the plan says
so. Metadata reading lives in `ytdlp_reader.py`.
"""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

from app.application.job_ports import CancelToken, ProgressCallback, StepFailedError
from app.domain.disk_estimate import says_disk_full
from app.domain.download_plan import is_finished_download
from app.domain.source import classify_ytdlp_error
from app.infrastructure.process import media_threads, run_streaming

logger = logging.getLogger(__name__)

# Best quality up to 1080p; among those prefer H.264/AAC, which every PC decodes quickly.
_FORMAT_SORT = "res:1080,vcodec:h264,acodec:aac"
_PROGRESS_PREFIX = "[progress]"
_PROGRESS_TEMPLATE = (
    f"download:{_PROGRESS_PREFIX} %(progress.downloaded_bytes)s %(progress.total_bytes)s "
    "%(progress.total_bytes_estimate)s"
)
# The smallest thing that has the sound: audio alone, else the worst video that carries it.
_AUDIO_FORMAT = "ba/w/b"
_NUMBER = re.compile(r"^\d+(\.\d+)?$")
_FRAGMENTS_AT_ONCE = "4"
# A connection that sends nothing for this long counts as lost, so a job never hangs for ever.
_SOCKET_TIMEOUT_SECONDS = 30


def build_download_command(
    url: str, target_stem: Path, section: tuple[int, int] | None, *, audio_only: bool = False
) -> list[str]:
    """The yt-dlp command line.

    `section` (seconds) limits it to that part of the video; `audio_only` fetches just the sound
    (for captions).

    `--force-keyframes-at-cuts` makes the cut exact, so the downloaded file starts exactly at the
    requested second and the clip can be cut from it with a known offset.
    """
    command = [
        sys.executable,
        *["-m", "yt_dlp", "--ignore-config", "--no-playlist", "--no-warnings", "--newline"],
        *["--no-mtime", "--retries", "5", "--fragment-retries", "5"],
        *["--socket-timeout", str(_SOCKET_TIMEOUT_SECONDS)],
        # The FFmpeg that yt-dlp starts to cut sections does not know that option; without its own
        # limit (in microseconds) it waits for ever on a connection that went silent.
        *["--downloader-args", f"ffmpeg_i:-rw_timeout {_SOCKET_TIMEOUT_SECONDS * 1_000_000}"],
        # It also stays within the app's thread limit.
        *["--downloader-args", f"ffmpeg_o:-threads {media_threads()}"],
        *["-N", _FRAGMENTS_AT_ONCE],
        *(
            ["-f", _AUDIO_FORMAT]
            if audio_only
            else ["-S", _FORMAT_SORT, "--merge-output-format", "mp4"]
        ),
        *["--progress-template", _PROGRESS_TEMPLATE],
        *["-o", f"{target_stem}.%(ext)s"],
    ]
    if section is not None:
        command += [
            "--download-sections",
            f"*{section[0]}-{section[1]}",
            "--force-keyframes-at-cuts",
        ]
    return [*command, "--", url]


def parse_progress_line(line: str) -> float | None:
    """The fraction (0..1) from a progress line, or `None` when the size is not known yet."""
    if not line.startswith(_PROGRESS_PREFIX):
        return None
    parts = line[len(_PROGRESS_PREFIX) :].split()
    if len(parts) != 3 or not _NUMBER.match(parts[0]):
        return None
    for total in parts[1:]:
        if _NUMBER.match(total) and float(total) > 0:
            return min(1.0, float(parts[0]) / float(total))
    return None


def find_downloaded(target_stem: Path) -> Path | None:
    """The finished file yt-dlp wrote for `target_stem` (unfinished pieces do not count)."""
    for path in sorted(target_stem.parent.glob(f"{target_stem.name}.*")):
        if is_finished_download(path.name, target_stem.name) and path.is_file():
            return path
    return None


class YtDlpProcessDownloader:
    """Runs `python -m yt_dlp`, the same package as the metadata reader (one yt-dlp on this PC)."""

    def download_section(
        self,
        url: str,
        section: tuple[int, int],
        target_stem: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> Path:
        """Download only seconds `section` of the video."""
        return self._run(url, target_stem, section, on_progress, cancel)

    def download_audio_section(
        self,
        url: str,
        section: tuple[int, int],
        target_stem: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> Path:
        """Download only the sound of seconds `section`."""
        return self._run(url, target_stem, section, on_progress, cancel, audio_only=True)

    def download_audio(
        self, url: str, target_stem: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> Path:
        """Download only the sound of the whole video; a stopped download is continued."""
        finished = find_downloaded(target_stem) if target_stem.parent.is_dir() else None
        if finished is not None:
            return finished
        return self._run(url, target_stem, None, on_progress, cancel, audio_only=True)

    def download_full(
        self, url: str, target_stem: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> Path:
        """Download the whole video once."""
        return self._run(url, target_stem, None, on_progress, cancel)

    @staticmethod
    def _run(
        url: str,
        target_stem: Path,
        section: tuple[int, int] | None,
        on_progress: ProgressCallback,
        cancel: CancelToken,
        *,
        audio_only: bool = False,
    ) -> Path:
        """Run yt-dlp and return the downloaded file.

        Raises:
            StepFailedError: with a code from `classify_ytdlp_error` (for example `no_internet`).
            Cancelled: when the job was cancelled.
        """
        target_stem.parent.mkdir(parents=True, exist_ok=True)

        def on_line(line: str) -> None:
            """Report the progress lines of yt-dlp."""
            fraction = parse_progress_line(line)
            if fraction is not None:
                on_progress(fraction)

        command = build_download_command(url, target_stem, section, audio_only=audio_only)
        code, tail = run_streaming(command, on_line, cancel)
        found = find_downloaded(target_stem)
        if code != 0 or found is None:
            logger.warning("yt-dlp failed (%s): %s", code, tail)
            reason = "disk_full" if says_disk_full(tail) else classify_ytdlp_error(tail).value
            raise StepFailedError(reason, tail)
        return found
