"""Tests for the pure Source rules: link cleaning, YouTube ids, error classes, metadata mapping."""

from typing import Any

import pytest

from app.domain.source import (
    LiveStatus,
    SourceError,
    SourceErrorCode,
    SourceKind,
    classify_ytdlp_error,
    normalize_link,
    source_from_info,
    youtube_video_id,
)

VIDEO_ID = "dQw4w9WgXcQ"


def test_normalize_link_trims_and_adds_scheme() -> None:
    assert normalize_link("  youtube.com/watch?v=abc  ") == "https://youtube.com/watch?v=abc"
    assert normalize_link("http://example.com/v") == "http://example.com/v"


@pytest.mark.parametrize(
    "text", ["", "   ", "hello", "two words.com", "ftp://example.com/a", "a://b"]
)
def test_normalize_link_rejects_non_links(text: str) -> None:
    with pytest.raises(SourceError) as caught:
        normalize_link(text)
    assert caught.value.code is SourceErrorCode.INVALID_LINK


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={VIDEO_ID}&t=10",
        f"https://youtu.be/{VIDEO_ID}?si=x",
        f"https://m.youtube.com/shorts/{VIDEO_ID}",
        f"https://www.youtube.com/live/{VIDEO_ID}",
        f"https://www.youtube.com/embed/{VIDEO_ID}",
    ],
)
def test_youtube_video_id_from_common_shapes(url: str) -> None:
    assert youtube_video_id(url) == VIDEO_ID


@pytest.mark.parametrize(
    "url",
    [
        "https://vimeo.com/123456",
        "https://www.youtube.com/watch?v=short",
        "https://www.youtube.com/@channel",
        "https://evil.com/watch?v=" + VIDEO_ID,
    ],
)
def test_youtube_video_id_is_none_for_other_links(url: str) -> None:
    assert youtube_video_id(url) is None


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("ERROR: [youtube] x: Private video. Sign in if you've been granted access", "unavailable"),
        ("ERROR: [youtube] x: Video unavailable", "unavailable"),
        ("ERROR: [youtube] x: This video is unavailable", "unavailable"),
        ("ERROR: [youtube] x: This video has been removed by the uploader", "unavailable"),
        (
            "ERROR: [youtube] x: Sign in to confirm your age. This video may be inappropriate",
            "login_required",
        ),
        ("ERROR: [youtube] x: Sign in to confirm you're not a bot", "login_required"),
        ("ERROR: Unsupported URL: https://example.com/page", "unsupported_site"),
        ("ERROR: [youtube] x: Premieres in 3 hours", "not_started"),
        (
            "ERROR: [youtube] x: Unable to download webpage: <urlopen error getaddrinfo failed>",
            "no_internet",
        ),
        (
            "ERROR: [youtube] x: Unable to extract player response; please report this issue on",
            "ytdlp_outdated",
        ),
        ("ERROR: something strange", "unknown"),
    ],
)
def test_classify_ytdlp_error(message: str, code: str) -> None:
    assert classify_ytdlp_error(message).value == code


def _info(**overrides: Any) -> dict[str, Any]:
    """Metadata as yt-dlp returns it, with changes."""
    info: dict[str, Any] = {
        "title": "My talk",
        "channel": "My Channel",
        "duration": 12345,
        "thumbnail": "https://i.ytimg.com/vi/x/maxres.jpg",
        "live_status": "not_live",
        "extractor_key": "Youtube",
        "formats": [
            {"vcodec": "avc1", "height": 1080},
            {"vcodec": "avc1", "height": 720},
            {"vcodec": "avc1", "height": 720},
            {"vcodec": "none", "height": None},
        ],
    }
    info.update(overrides)
    return info


def test_source_from_info_maps_metadata() -> None:
    url = f"https://www.youtube.com/watch?v={VIDEO_ID}"
    source = source_from_info("id1", url, _info())
    assert source.kind is SourceKind.LINK
    assert (source.title, source.channel, source.duration_seconds) == (
        "My talk",
        "My Channel",
        12345,
    )
    assert source.youtube_video_id == VIDEO_ID
    assert source.available_heights == (1080, 720)
    assert source.is_clippable


@pytest.mark.parametrize(
    "message",
    [
        "Error opening input files: Error number -138 occurred\nERROR: ffmpeg exited with code 1",
        "Got error: Failed to establish a new connection: [WinError 10061]. Giving up",
        "Got error: 145 bytes read, 626 more expected. Giving up after 5 retries",
        "Error opening input files: I/O error. ffmpeg exited with code 4294967291",
    ],
)
def test_classify_lost_connection_as_no_internet(message: str) -> None:
    """Messages seen when the connection was cut during a real download."""
    assert classify_ytdlp_error(message) is SourceErrorCode.NO_INTERNET


def test_source_from_info_video_under_a_second_is_not_clippable() -> None:
    """The shortest clip is one second, so half a second of video offers nothing."""
    assert not source_from_info("id", "https://a.com/v", _info(duration=0.5)).is_clippable


def test_source_from_info_four_hour_video_is_clippable() -> None:
    assert source_from_info("id", "https://a.com/v", _info(duration=4 * 3600)).is_clippable


def test_finished_live_stream_is_a_normal_video() -> None:
    source = source_from_info("id", "https://a.com/v", _info(live_status="was_live"))
    assert source.live_status is LiveStatus.WAS_LIVE
    assert source.is_clippable


@pytest.mark.parametrize("status", ["is_live", "is_upcoming", "post_live"])
def test_running_streams_are_not_clippable(status: str) -> None:
    source = source_from_info("id", "https://a.com/v", _info(live_status=status, duration=None))
    assert not source.is_clippable


def test_legacy_is_live_flag_is_honoured() -> None:
    info = _info(duration=None)
    del info["live_status"]
    info["is_live"] = True
    assert source_from_info("id", "https://a.com/v", info).live_status is LiveStatus.IS_LIVE


def test_missing_fields_fall_back_safely() -> None:
    source = source_from_info("id", "https://a.com/v", {"uploader": "Someone", "duration": None})
    assert source.title == "https://a.com/v"
    assert source.channel == "Someone"
    assert source.duration_seconds is None
    assert not source.is_clippable


def test_playlist_uses_first_entry_and_empty_playlist_fails() -> None:
    source = source_from_info("id", "https://a.com/p", {"entries": [None, _info(title="First")]})
    assert source.title == "First"
    with pytest.raises(SourceError):
        source_from_info("id", "https://a.com/p", {"entries": []})
