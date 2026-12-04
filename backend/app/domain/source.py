"""The video a person chose to make clips from, plus the rules around links and errors.

Pure Python: no yt-dlp, FFmpeg, HTTP or database imports, so everything here is unit-tested
with plain values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.domain.clip_settings import MIN_CLIP_SECONDS
from app.domain.vertical_framing import is_already_vertical


class SourceKind(StrEnum):
    """Where the video comes from."""

    LINK = "link"
    FILE = "file"


class LiveStatus(StrEnum):
    """Live state reported by the site. `WAS_LIVE` (a finished stream) is a normal video."""

    NOT_LIVE = "not_live"
    IS_LIVE = "is_live"
    IS_UPCOMING = "is_upcoming"
    POST_LIVE = "post_live"
    WAS_LIVE = "was_live"


class SourceErrorCode(StrEnum):
    """Why a source could not be read. The frontend maps each code to a friendly message."""

    INVALID_LINK = "invalid_link"
    UNAVAILABLE = "unavailable"
    LOGIN_REQUIRED = "login_required"
    UNSUPPORTED_SITE = "unsupported_site"
    NOT_STARTED = "not_started"
    NO_INTERNET = "no_internet"
    YTDLP_OUTDATED = "ytdlp_outdated"
    FILE_NOT_FOUND = "file_not_found"
    NOT_A_VIDEO = "not_a_video"
    UPDATE_FAILED = "update_failed"
    UNKNOWN = "unknown"


class SourceError(Exception):
    """A source problem with a stable code; `detail` keeps the raw technical message."""

    def __init__(self, code: SourceErrorCode, detail: str = "") -> None:
        """Store the code and the technical detail (shown only in a "details" line)."""
        super().__init__(detail or code.value)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class Source:
    """One chosen video. Nothing about it has been downloaded."""

    id: str
    kind: SourceKind
    title: str
    duration_seconds: float | None
    live_status: LiveStatus = LiveStatus.NOT_LIVE
    url: str | None = None
    file_path: str | None = None
    channel: str | None = None
    thumbnail_url: str | None = None
    youtube_video_id: str | None = None
    extractor: str | None = None
    available_heights: tuple[int, ...] = ()
    width: int | None = None
    height: int | None = None

    @property
    def is_vertical(self) -> bool:
        """True for 9:16 or taller (a phone video); an unknown size counts as no."""
        return is_already_vertical(self.width or 0, self.height or 0)

    @property
    def is_clippable(self) -> bool:
        """True when clips can be made now.

        Not live, not upcoming, not still processing, and at least one whole second long (the
        shortest clip there is).
        """
        blocked = {LiveStatus.IS_LIVE, LiveStatus.IS_UPCOMING, LiveStatus.POST_LIVE}
        return self.live_status not in blocked and (self.duration_seconds or 0) >= MIN_CLIP_SECONDS


_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_PATH_PREFIXES = ("shorts", "live", "embed", "v")


def normalize_link(text: str) -> str:
    """Clean what a person pasted into an http(s) address.

    A missing scheme is added (`youtube.com/watch?v=...` works). Spaces inside the text or a host
    without a dot mean it is not a link.

    Raises:
        SourceError: with `INVALID_LINK` when the text cannot be a web address.
    """
    text = text.strip()
    if not text or re.search(r"\s", text):
        raise SourceError(SourceErrorCode.INVALID_LINK, text)
    candidate = (
        text if re.match(r"^[a-z][a-z0-9+.-]*://", text, re.IGNORECASE) else f"https://{text}"
    )
    parsed = urlparse(candidate)
    host = parsed.hostname or ""
    if parsed.scheme not in {"http", "https"} or "." not in host:
        raise SourceError(SourceErrorCode.INVALID_LINK, text)
    return candidate


def youtube_video_id(url: str) -> str | None:
    """Return the 11-character YouTube video id of a link, or `None` for other sites/links."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    parts = [part for part in parsed.path.split("/") if part]
    candidate: str | None = None
    if host == "youtu.be" and parts:
        candidate = parts[0]
    elif host in _YOUTUBE_HOSTS:
        if parsed.path == "/watch":
            candidate = parse_qs(parsed.query).get("v", [None])[0]
        elif len(parts) >= 2 and parts[0] in _YOUTUBE_PATH_PREFIXES:
            candidate = parts[1]
    return candidate if candidate and _YOUTUBE_ID.match(candidate) else None


# Order matters: "Private video. Sign in if..." must count as unavailable, not as login.
_ERROR_PATTERNS: tuple[tuple[SourceErrorCode, tuple[str, ...]], ...] = (
    (SourceErrorCode.NOT_STARTED, ("live event will begin", "premieres in")),
    (
        SourceErrorCode.UNAVAILABLE,
        (
            "private video",
            "video unavailable",
            "is unavailable",
            "has been removed",
            "removed by the uploader",
            "no longer available",
            "is not available",
            "does not exist",
            "account associated with this video has been terminated",
            "http error 404",
        ),
    ),
    (
        SourceErrorCode.LOGIN_REQUIRED,
        (
            "sign in",
            "log in",
            "login",
            "age-restricted",
            "confirm your age",
            "members-only",
            "join this channel",
            "cookies",
        ),
    ),
    (SourceErrorCode.UNSUPPORTED_SITE, ("unsupported url",)),
    (
        SourceErrorCode.NO_INTERNET,
        (
            "getaddrinfo failed",
            "name resolution",
            "network is unreachable",
            "timed out",
            "connection refused",
            "connection reset",
            "connection aborted",
            "failed to establish a new connection",
            # What yt-dlp says when a download stops half way.
            "more expected",
            # FFmpeg on Windows gives network errors as numbers: timed out, aborted, reset,
            # timed out (socket) and refused.
            "error number -138",
            "error number -10053",
            "error number -10054",
            "error number -10060",
            "error number -10061",
            # FFmpeg gave up on a connection that went silent.
            "error opening input files: i/o error",
            "no route to host",
            "unable to download webpage",
            "unable to connect",
        ),
    ),
    (
        SourceErrorCode.YTDLP_OUTDATED,
        (
            "unable to extract",
            "nsig extraction failed",
            "signature extraction failed",
            "please report this issue",
            "update yt-dlp",
            "only images are available",
        ),
    ),
)


def classify_ytdlp_error(message: str) -> SourceErrorCode:
    """Map a yt-dlp error message to a `SourceErrorCode` by looking for known phrases."""
    lowered = message.lower()
    for code, phrases in _ERROR_PATTERNS:
        if any(phrase in lowered for phrase in phrases):
            return code
    return SourceErrorCode.UNKNOWN


def _available_heights(formats: object) -> tuple[int, ...]:
    """Distinct video heights (largest first) from yt-dlp's format list."""
    if not isinstance(formats, list):
        return ()
    heights = {
        int(item["height"])
        for item in formats
        if isinstance(item, dict)
        and item.get("vcodec") not in (None, "none")
        and isinstance(item.get("height"), int | float)
    }
    return tuple(sorted(heights, reverse=True))


def _frame_size(info: dict[str, Any]) -> tuple[int | None, int | None]:
    """Picture size from the metadata, or from its tallest video format when it has none."""
    width, height = info.get("width"), info.get("height")
    if isinstance(width, int | float) and isinstance(height, int | float) and width and height:
        return int(width), int(height)
    formats = info.get("formats")
    sized = [
        item
        for item in (formats if isinstance(formats, list) else [])
        if isinstance(item, dict)
        and item.get("vcodec") not in (None, "none")
        and isinstance(item.get("width"), int | float)
        and isinstance(item.get("height"), int | float)
    ]
    if not sized:
        return None, None
    best = max(sized, key=lambda item: item["height"])
    return int(best["width"]), int(best["height"])


def _text(value: object) -> str | None:
    """A non-empty string or `None`."""
    return value if isinstance(value, str) and value.strip() else None


def source_from_info(source_id: str, url: str, info: dict[str, Any]) -> Source:
    """Build a link `Source` from yt-dlp's metadata dictionary.

    Playlists use their first entry. The live state comes from yt-dlp's `live_status`; older
    extractors only set `is_live`, which is honoured too.

    Raises:
        SourceError: with `UNKNOWN` when yt-dlp returned nothing usable.
    """
    entries = info.get("entries")
    if isinstance(entries, list):
        first = next((entry for entry in entries if isinstance(entry, dict)), None)
        if first is None:
            raise SourceError(SourceErrorCode.UNAVAILABLE, "The link has no videos.")
        info = first
    raw_status = info.get("live_status")
    try:
        status = LiveStatus(raw_status) if raw_status else LiveStatus.NOT_LIVE
    except ValueError:
        status = LiveStatus.NOT_LIVE
    if status is LiveStatus.NOT_LIVE and info.get("is_live") is True:
        status = LiveStatus.IS_LIVE
    duration = info.get("duration")
    width, height = _frame_size(info)
    return Source(
        id=source_id,
        kind=SourceKind.LINK,
        url=url,
        title=_text(info.get("title")) or url,
        channel=_text(info.get("channel")) or _text(info.get("uploader")),
        duration_seconds=float(duration) if isinstance(duration, int | float) else None,
        thumbnail_url=_text(info.get("thumbnail")),
        live_status=status,
        youtube_video_id=youtube_video_id(url),
        extractor=_text(info.get("extractor_key")),
        available_heights=_available_heights(info.get("formats")),
        width=width,
        height=height,
    )
