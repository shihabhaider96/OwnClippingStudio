"""Tests for the Source HTTP API with faked yt-dlp, ffprobe, file dialog and updater."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import maintenance as maintenance_api
from app.api import source as source_api
from app.application.source_ports import MediaFileInfo
from app.config import Settings
from app.domain.source import SourceError, SourceErrorCode
from app.main import create_app
from tests.job_fakes import FakeThumbnails

INFO = {
    "title": "Long lecture",
    "channel": "Uni",
    "duration": 4 * 3600,
    "thumbnail": "https://i.ytimg.com/vi/x/hq.jpg",
    "live_status": "not_live",
    "formats": [{"vcodec": "avc1", "height": 1080}],
}


class Reader:
    """Canned metadata reader."""

    def __init__(self) -> None:
        """Answer with the sample video until a test says otherwise."""
        self.info: dict[str, Any] = dict(INFO)
        self.error: SourceError | None = None

    def read(self, url: str) -> dict[str, Any]:
        """The configured metadata or failure."""
        if self.error:
            raise self.error
        return self.info


class Probe:
    """Canned file probe."""

    def probe(self, path: str) -> MediaFileInfo:
        """Every file is a video of one minute."""
        return MediaFileInfo(60.0, True)


class Picker:
    """Canned file dialog."""

    def __init__(self) -> None:
        """Nothing is picked until a test sets a path."""
        self.path: str | None = None

    def pick(self) -> str | None:
        """The configured path, `None` for a closed dialog."""
        return self.path


class Updater:
    """Canned updater."""

    def __init__(self) -> None:
        """Succeed unless a test sets an error."""
        self.error: SourceError | None = None

    def update(self) -> str:
        """Report a new version, or fail as told."""
        if self.error:
            raise self.error
        return "2099.01.01"


@pytest.fixture
def fakes() -> dict[str, Any]:
    """The fake ports used by the client fixture."""
    return {
        "reader": Reader(),
        "picker": Picker(),
        "updater": Updater(),
        "thumbs": FakeThumbnails(),
    }


@pytest.fixture
def app(tmp_path: Path, fakes: dict[str, Any]) -> FastAPI:
    """App with a temporary data folder and every external port replaced by a fake."""
    application = create_app(Settings(data_dir=tmp_path / "data"))
    application.dependency_overrides[source_api.get_metadata_reader] = lambda: fakes["reader"]
    application.dependency_overrides[source_api.get_media_probe] = lambda: Probe()
    application.dependency_overrides[source_api.get_file_picker] = lambda: fakes["picker"]
    application.dependency_overrides[maintenance_api.get_updater] = lambda: fakes["updater"]
    application.dependency_overrides[source_api.get_thumbnails] = lambda: fakes["thumbs"]
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Test client with start-up (migrations) run."""
    with TestClient(app) as test_client:
        yield test_client


def test_read_link_returns_metadata_and_keeps_it_across_requests(client: TestClient) -> None:
    response = client.post(
        "/api/source/link", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
    )
    body = response.json()
    assert response.status_code == 200
    assert body["title"] == "Long lecture"
    assert body["duration_seconds"] == 4 * 3600
    assert body["youtube_video_id"] == "dQw4w9WgXcQ"
    assert body["is_clippable"] is True
    assert body["available_heights"] == [1080]
    assert client.get("/api/source").json()["source"]["id"] == body["id"]


def test_live_stream_is_reported_not_clippable(client: TestClient, fakes: dict[str, Any]) -> None:
    fakes["reader"].info = {**INFO, "live_status": "is_live", "duration": None}
    body = client.post("/api/source/link", json={"url": "https://a.com/live"}).json()
    assert body["live_status"] == "is_live"
    assert body["is_clippable"] is False


@pytest.mark.parametrize(
    ("code", "status"),
    [
        (SourceErrorCode.UNAVAILABLE, 404),
        (SourceErrorCode.LOGIN_REQUIRED, 403),
        (SourceErrorCode.UNSUPPORTED_SITE, 422),
        (SourceErrorCode.NO_INTERNET, 503),
        (SourceErrorCode.YTDLP_OUTDATED, 502),
    ],
)
def test_reader_errors_become_coded_answers(
    client: TestClient, fakes: dict[str, Any], code: SourceErrorCode, status: int
) -> None:
    fakes["reader"].error = SourceError(code, "raw message")
    response = client.post("/api/source/link", json={"url": "https://a.com/v"})
    assert response.status_code == status
    assert response.json() == {"error": {"code": code.value, "detail": "raw message"}}


def test_invalid_link_is_rejected(client: TestClient) -> None:
    response = client.post("/api/source/link", json={"url": "hello there"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_link"


def test_no_source_then_clear(client: TestClient) -> None:
    assert client.get("/api/source").json() == {"source": None}
    client.post("/api/source/link", json={"url": "https://a.com/v"})
    assert client.delete("/api/source").status_code == 204
    assert client.get("/api/source").json() == {"source": None}


def test_pick_file_registers_it_and_streams_only_that_file(
    client: TestClient, tmp_path: Path, fakes: dict[str, Any]
) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"0123456789")
    fakes["picker"].path = str(video)
    body = client.post("/api/source/file/pick").json()["source"]
    assert (body["kind"], body["title"]) == ("file", "clip")
    assert body["file_name"] == "clip.mp4"
    assert body["file_size_bytes"] == 10
    assert body["folder"] == str(tmp_path)
    assert body["file_path"] == str(video)
    assert body["thumbnail_url"] == f"/api/source/file/thumbnail?v={body['id']}"
    streamed = client.get("/api/source/file", headers={"Range": "bytes=2-4"})
    assert streamed.status_code == 206
    assert streamed.content == b"234"


def test_a_local_file_gets_a_picture_from_about_ten_percent_in(
    client: TestClient, tmp_path: Path, fakes: dict[str, Any]
) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"0123456789")
    fakes["picker"].path = str(video)
    body = client.post("/api/source/file/pick").json()["source"]
    picture = client.get(body["thumbnail_url"])
    assert picture.status_code == 200 and picture.headers["content-type"] == "image/jpeg"
    assert fakes["thumbs"].made == [f"source_{body['id']}"]
    assert fakes["thumbs"].asked == [(60.0, 0.10)]
    fakes["thumbs"].fail = True
    assert client.get(body["thumbnail_url"]).status_code == 404


def test_a_link_has_no_local_picture_and_no_file_details(client: TestClient) -> None:
    assert client.get("/api/source/file/thumbnail").status_code == 404
    body = client.post("/api/source/link", json={"url": "https://a.com/v"}).json()
    assert body["file_name"] is None and body["folder"] is None and body["file_path"] is None
    assert client.get("/api/source/file/thumbnail").status_code == 404


def test_cancelled_file_dialog_changes_nothing(client: TestClient) -> None:
    assert client.post("/api/source/file/pick").json() == {"source": None}


def test_register_file_by_path_reports_missing_file(client: TestClient, tmp_path: Path) -> None:
    response = client.post("/api/source/file", json={"path": str(tmp_path / "missing.mp4")})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "file_not_found"


def test_stream_needs_a_local_file_source(client: TestClient) -> None:
    assert client.get("/api/source/file").status_code == 404
    client.post("/api/source/link", json={"url": "https://a.com/v"})
    assert client.get("/api/source/file").status_code == 404


def test_update_yt_dlp(client: TestClient, fakes: dict[str, Any]) -> None:
    assert client.post("/api/tools/yt-dlp/update").json() == {"version": "2099.01.01"}
    fakes["updater"].error = SourceError(SourceErrorCode.UPDATE_FAILED, "pip failed")
    response = client.post("/api/tools/yt-dlp/update")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "update_failed"
