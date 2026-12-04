"""Tests for the Source use cases with fake ports (no yt-dlp, no ffprobe, no database)."""

from pathlib import Path
from typing import Any

import pytest

from app.application.source_ports import MediaFileInfo
from app.application.source_use_cases import (
    ClearSource,
    GetCurrentSource,
    ReadLinkMetadata,
    RegisterLocalFile,
    UpdateYtDlp,
)
from app.domain.source import Source, SourceError, SourceErrorCode, SourceKind


class FakeRepository:
    """In-memory session store."""

    def __init__(self) -> None:
        """Start without a stored source."""
        self.stored: Source | None = None

    def save(self, source: Source) -> None:
        """Keep the source in memory."""
        self.stored = source

    def current(self) -> Source | None:
        """The stored source."""
        return self.stored

    def clear(self) -> None:
        """Forget it."""
        self.stored = None


class FakeReader:
    """Returns canned metadata and remembers which URL it was asked for."""

    def __init__(
        self, info: dict[str, Any] | None = None, error: SourceError | None = None
    ) -> None:
        """Take the metadata or the failure to answer with."""
        self.info = info or {"title": "T", "duration": 60}
        self.error = error
        self.urls: list[str] = []

    def read(self, url: str) -> dict[str, Any]:
        """Record the link and answer."""
        self.urls.append(url)
        if self.error:
            raise self.error
        return self.info


class FakeProbe:
    """Returns a canned probe result."""

    def __init__(self, info: MediaFileInfo) -> None:
        """Take the file description to report."""
        self.info = info

    def probe(self, path: str) -> MediaFileInfo:
        """Report it."""
        return self.info


def test_read_link_saves_the_source() -> None:
    repository, reader = FakeRepository(), FakeReader()
    source = ReadLinkMetadata(reader, repository).execute("  example.com/video  ")
    assert reader.urls == ["https://example.com/video"]
    assert repository.stored == source
    assert source.title == "T"


def test_read_link_rejects_invalid_text_before_reading() -> None:
    repository, reader = FakeRepository(), FakeReader()
    with pytest.raises(SourceError) as caught:
        ReadLinkMetadata(reader, repository).execute("not a link")
    assert caught.value.code is SourceErrorCode.INVALID_LINK
    assert reader.urls == []


def test_read_link_keeps_previous_source_when_reading_fails() -> None:
    repository = FakeRepository()
    previous = ReadLinkMetadata(FakeReader(), repository).execute("https://a.com/1")
    failing = FakeReader(error=SourceError(SourceErrorCode.LOGIN_REQUIRED, "Sign in"))
    with pytest.raises(SourceError):
        ReadLinkMetadata(failing, repository).execute("https://a.com/2")
    assert repository.stored == previous


def test_register_file_saves_name_and_duration(tmp_path: Path) -> None:
    video = tmp_path / "holiday.mp4"
    video.write_bytes(b"x")
    repository = FakeRepository()
    source = RegisterLocalFile(FakeProbe(MediaFileInfo(95.5, True)), repository).execute(
        f' "{video}" '
    )
    assert source.kind is SourceKind.FILE
    assert (source.title, source.duration_seconds, source.file_path) == (
        "holiday",
        95.5,
        str(video),
    )
    assert repository.stored == source


def test_register_file_rejects_missing_file(tmp_path: Path) -> None:
    with pytest.raises(SourceError) as caught:
        RegisterLocalFile(FakeProbe(MediaFileInfo(1, True)), FakeRepository()).execute(
            str(tmp_path / "nope.mp4")
        )
    assert caught.value.code is SourceErrorCode.FILE_NOT_FOUND


@pytest.mark.parametrize("info", [MediaFileInfo(60, False), MediaFileInfo(0, True)])
def test_register_file_rejects_non_video(tmp_path: Path, info: MediaFileInfo) -> None:
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"x")
    with pytest.raises(SourceError) as caught:
        RegisterLocalFile(FakeProbe(info), FakeRepository()).execute(str(audio))
    assert caught.value.code is SourceErrorCode.NOT_A_VIDEO


def test_get_and_clear_current_source() -> None:
    repository = FakeRepository()
    assert GetCurrentSource(repository).execute() is None
    source = ReadLinkMetadata(FakeReader(), repository).execute("https://a.com/1")
    assert GetCurrentSource(repository).execute() == source
    ClearSource(repository).execute()
    assert GetCurrentSource(repository).execute() is None


def test_update_yt_dlp_returns_the_new_version() -> None:
    class Updater:
        """An update that always succeeds."""

        def update(self) -> str:
            """Report a new version."""
            return "2099.01.01"

    assert UpdateYtDlp(Updater()).execute() == "2099.01.01"
