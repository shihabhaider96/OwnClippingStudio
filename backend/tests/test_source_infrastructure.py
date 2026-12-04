"""Tests for the SQLite repository, the ffprobe parser and the yt-dlp wrapper (mocked)."""

import json
import sys
import types
from pathlib import Path
from typing import Any, ClassVar

import pytest

from app.domain.source import LiveStatus, Source, SourceError, SourceErrorCode, SourceKind
from app.infrastructure import database
from app.infrastructure.media_probe import parse_probe_output
from app.infrastructure.source_repository import SqliteSourceRepository
from app.infrastructure.ytdlp_reader import YtDlpMetadataReader


def _repository(tmp_path: Path) -> SqliteSourceRepository:
    """A repository over a fresh database."""
    db_path = tmp_path / "jobs.db"
    connection = database.connect(db_path)
    database.migrate(connection)
    connection.close()
    return SqliteSourceRepository(db_path)


def _source(title: str = "Talk") -> Source:
    """A stored link source."""
    return Source(
        id="abc",
        kind=SourceKind.LINK,
        title=title,
        duration_seconds=3600.0,
        live_status=LiveStatus.WAS_LIVE,
        url="https://a.com/v",
        channel="Chan",
        available_heights=(1080, 720),
    )


def test_repository_round_trip_replace_and_clear(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    assert repository.current() is None
    repository.save(_source("First"))
    assert repository.current() == _source("First")
    repository.save(_source("Second"))
    assert repository.current() == _source("Second")
    repository.clear()
    assert repository.current() is None


def test_repository_survives_reopening_the_database(tmp_path: Path) -> None:
    _repository(tmp_path).save(_source())
    assert SqliteSourceRepository(tmp_path / "jobs.db").current() == _source()


def test_parse_probe_output() -> None:
    output = json.dumps(
        {
            "format": {"duration": "125.5"},
            "streams": [{"codec_type": "audio"}, {"codec_type": "video", "disposition": {}}],
        }
    )
    info = parse_probe_output(output)
    assert (info.duration_seconds, info.has_video) == (125.5, True)


def test_parse_probe_output_ignores_cover_art_and_bad_values() -> None:
    cover = {"codec_type": "video", "disposition": {"attached_pic": 1}}
    info = parse_probe_output(json.dumps({"format": {}, "streams": [cover]}))
    assert (info.duration_seconds, info.has_video) == (0.0, False)
    with pytest.raises(SourceError):
        parse_probe_output("not json")


class _FakeYoutubeDL:
    """Stands in for yt_dlp.YoutubeDL and records the options it was created with."""

    instances: ClassVar[list["_FakeYoutubeDL"]] = []
    result: ClassVar[dict[str, Any] | Exception] = {"title": "Hi"}

    def __init__(self, options: dict[str, Any]) -> None:
        """Keep the options and every instance."""
        self.options = options
        self.requested: list[tuple[str, bool]] = []
        _FakeYoutubeDL.instances.append(self)

    def __enter__(self) -> "_FakeYoutubeDL":
        """Used as a context manager, like the real class."""
        return self

    def __exit__(self, *_: object) -> None:
        """Nothing to release."""
        return None

    def extract_info(self, url: str, download: bool) -> dict[str, Any]:
        """Record the call and answer with the configured result."""
        self.requested.append((url, download))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def sanitize_info(self, info: dict[str, Any]) -> dict[str, Any]:
        """The sample data is already plain."""
        return info


class _FakeDownloadError(Exception):
    """Stands in for yt_dlp.utils.DownloadError."""


@pytest.fixture
def fake_yt_dlp(monkeypatch: pytest.MonkeyPatch) -> type[_FakeYoutubeDL]:
    """Install a fake `yt_dlp` package so no real yt-dlp or network is used."""
    _FakeYoutubeDL.instances = []
    _FakeYoutubeDL.result = {"title": "Hi"}
    module = types.ModuleType("yt_dlp")
    module.YoutubeDL = _FakeYoutubeDL  # type: ignore[attr-defined]
    utils = types.ModuleType("yt_dlp.utils")
    utils.DownloadError = _FakeDownloadError  # type: ignore[attr-defined]
    module.utils = utils  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "yt_dlp", module)
    monkeypatch.setitem(sys.modules, "yt_dlp.utils", utils)
    return _FakeYoutubeDL


def test_reader_never_downloads(fake_yt_dlp: type[_FakeYoutubeDL]) -> None:
    info = YtDlpMetadataReader().read("https://a.com/v")
    assert info == {"title": "Hi"}
    instance = fake_yt_dlp.instances[0]
    assert instance.requested == [("https://a.com/v", False)]
    assert instance.options["skip_download"] is True
    assert instance.options["noplaylist"] is True


@pytest.mark.parametrize(
    ("message", "code"),
    [
        (
            "ERROR: Private video. Sign in if you've been granted access",
            SourceErrorCode.UNAVAILABLE,
        ),
        ("ERROR: Sign in to confirm your age", SourceErrorCode.LOGIN_REQUIRED),
        ("ERROR: Unsupported URL: https://x.com", SourceErrorCode.UNSUPPORTED_SITE),
        ("ERROR: Unable to extract nsig function", SourceErrorCode.YTDLP_OUTDATED),
    ],
)
def test_reader_translates_download_errors(
    fake_yt_dlp: type[_FakeYoutubeDL], message: str, code: SourceErrorCode
) -> None:
    fake_yt_dlp.result = _FakeDownloadError(message)
    with pytest.raises(SourceError) as caught:
        YtDlpMetadataReader().read("https://a.com/v")
    assert caught.value.code is code
    assert message in caught.value.detail


def test_reader_treats_socket_errors_as_no_internet(fake_yt_dlp: type[_FakeYoutubeDL]) -> None:
    fake_yt_dlp.result = ConnectionResetError("reset")
    with pytest.raises(SourceError) as caught:
        YtDlpMetadataReader().read("https://a.com/v")
    assert caught.value.code is SourceErrorCode.NO_INTERNET


def test_reader_rejects_empty_answer(fake_yt_dlp: type[_FakeYoutubeDL]) -> None:
    fake_yt_dlp.result = {}
    with pytest.raises(SourceError):
        YtDlpMetadataReader().read("https://a.com/v")


def test_probe_reports_sound_and_frame_rate() -> None:
    output = json.dumps(
        {
            "format": {"duration": "10"},
            "streams": [
                {
                    "codec_type": "video",
                    "width": 640,
                    "height": 360,
                    "avg_frame_rate": "30000/1001",
                },
                {"codec_type": "audio"},
            ],
        }
    )
    info = parse_probe_output(output)
    assert info.has_audio and info.frame_rate == pytest.approx(29.97, abs=0.001)
    silent = parse_probe_output(
        '{"streams": [{"codec_type": "video", "width": 2, "height": 2, "avg_frame_rate": "0/0"}]}'
    )
    assert not silent.has_audio and silent.frame_rate is None
