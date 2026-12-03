"""yt-dlp wrapper that reads a link's metadata without downloading anything."""

from __future__ import annotations

from typing import Any

from app.domain.source import SourceError, SourceErrorCode, classify_ytdlp_error

_SOCKET_TIMEOUT_SECONDS = 20


class YtDlpMetadataReader:
    """Reads title, channel, duration, thumbnail, live state and formats via yt-dlp."""

    def read(self, url: str) -> dict[str, Any]:
        """Return yt-dlp's metadata dictionary for `url` (`download=False`: nothing is saved).

        yt-dlp is imported here, not at module level, so that after "Update yt-dlp" the newly
        installed version is picked up without restarting the server.

        Raises:
            SourceError: with a code from `classify_ytdlp_error`, or `NO_INTERNET` for socket
                errors raised outside yt-dlp's own handling.
        """
        import yt_dlp
        from yt_dlp.utils import DownloadError

        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "playlist_items": "1",
            "socket_timeout": _SOCKET_TIMEOUT_SECONDS,
        }
        try:
            with yt_dlp.YoutubeDL(options) as downloader:
                info = downloader.extract_info(url, download=False)
                sanitized: dict[str, Any] | None = downloader.sanitize_info(info)
        except DownloadError as error:
            message = str(error)
            raise SourceError(classify_ytdlp_error(message), message) from error
        except OSError as error:
            raise SourceError(SourceErrorCode.NO_INTERNET, str(error)) from error
        if not sanitized:
            raise SourceError(SourceErrorCode.UNAVAILABLE, "yt-dlp returned no information.")
        return sanitized
