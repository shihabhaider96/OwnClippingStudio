"""Finds a direct video URL for a link (no download), so ffmpeg can read just one frame."""

from __future__ import annotations

import threading
import time
from typing import Any

from app.application.preview_ports import StreamLocation
from app.domain.source import SourceError, SourceErrorCode, classify_ytdlp_error

_SOCKET_TIMEOUT_SECONDS = 20
# Stream addresses expire after hours; reusing one for minutes keeps slider changes fast.
_CACHE_SECONDS = 20 * 60
# A small picture is enough for a 270x480 preview and starts fast.
_PREVIEW_FORMAT = "bv*[height<=720]/b[height<=720]/bv*/b"


class YtDlpStreamResolver:
    """Asks yt-dlp for the address of a video stream instead of downloading it."""

    def __init__(self) -> None:
        """Start with an empty address cache (shared by the worker threads, so it has a lock)."""
        self._cache: dict[str, tuple[float, StreamLocation]] = {}
        self._lock = threading.Lock()

    def resolve(self, url: str) -> StreamLocation:
        """Return a URL (and the HTTP headers it needs) that ffmpeg can read.

        A recent answer for the same link is reused instead of asking the site again.

        Raises:
            SourceError: with a code from `classify_ytdlp_error`, or `NO_INTERNET`.
        """
        with self._lock:
            cached = self._cache.get(url)
        if cached and time.monotonic() - cached[0] < _CACHE_SECONDS:
            return cached[1]
        location = self._ask_site(url)
        with self._lock:
            self._cache[url] = (time.monotonic(), location)
        return location

    def _ask_site(self, url: str) -> StreamLocation:
        """Ask yt-dlp for the stream (no download)."""
        import yt_dlp
        from yt_dlp.utils import DownloadError

        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "format": _PREVIEW_FORMAT,
            "socket_timeout": _SOCKET_TIMEOUT_SECONDS,
        }
        try:
            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.sanitize_info(downloader.extract_info(url, download=False))
        except DownloadError as error:
            message = str(error)
            raise SourceError(classify_ytdlp_error(message), message) from error
        except OSError as error:
            raise SourceError(SourceErrorCode.NO_INTERNET, str(error)) from error
        return stream_from_info(info)


def stream_from_info(info: dict[str, Any] | None) -> StreamLocation:
    """Pick the video stream out of yt-dlp's answer (separate so tests can feed it).

    Raises:
        SourceError: `UNAVAILABLE` when the answer holds no stream address.
    """
    if not info:
        raise SourceError(SourceErrorCode.UNAVAILABLE, "yt-dlp returned no information.")
    chosen: dict[str, Any] = info
    requested = info.get("requested_formats")
    if isinstance(requested, list) and requested:
        video = next((item for item in requested if item.get("vcodec") not in (None, "none")), None)
        chosen = video or requested[0]
    address = chosen.get("url")
    if not isinstance(address, str) or not address:
        raise SourceError(SourceErrorCode.UNAVAILABLE, "No stream address was found.")
    headers = chosen.get("http_headers") or info.get("http_headers") or {}
    return StreamLocation(address, {str(k): str(v) for k, v in headers.items()})
