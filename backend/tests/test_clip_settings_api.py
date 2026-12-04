"""Tests for the Clip Settings API, the framing filter and the ffmpeg/yt-dlp helpers (all faked)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import clip_settings as api
from app.api import source as source_api
from app.application.clip_settings_use_cases import PreviewError
from app.application.preview_ports import StreamLocation
from app.application.source_ports import MediaFileInfo
from app.config import Settings
from app.domain.clip_settings import OutputMode
from app.domain.framing import framing_filter
from app.domain.source import SourceError, SourceErrorCode
from app.infrastructure.ffmpeg_frame import build_frame_command
from app.infrastructure.ytdlp_stream import stream_from_info
from app.main import create_app


class Reader:
    """Canned metadata reader."""

    def __init__(self) -> None:
        """A landscape video that a test can change."""
        self.info: dict[str, Any] = {
            "title": "Talk",
            "duration": 100,
            "width": 1920,
            "height": 1080,
            "live_status": "not_live",
        }

    def read(self, url: str) -> dict[str, Any]:
        """Answer with the configured metadata."""
        return self.info


class Probe:
    """Canned file probe (a vertical phone video)."""

    def probe(self, path: str) -> MediaFileInfo:
        """Every file is a vertical minute."""
        return MediaFileInfo(60.0, True, 1080, 1920)


class Resolver:
    """Canned stream finder."""

    def __init__(self) -> None:
        """Remember the links asked for."""
        self.urls: list[str] = []

    def resolve(self, url: str) -> StreamLocation:
        """Answer with a made-up stream address."""
        self.urls.append(url)
        return StreamLocation("https://cdn.example/video.mp4", {"User-Agent": "x"})


class Grabber:
    """Records what it was asked and returns fake JPEG bytes."""

    def __init__(self) -> None:
        """Remember the frames asked for."""
        self.calls: list[tuple[StreamLocation, float, str]] = []
        self.error: PreviewError | None = None

    def grab(self, source: StreamLocation, seconds: float, video_filter: str) -> bytes:
        """Answer with a tiny stand-in picture, or fail as told."""
        if self.error:
            raise self.error
        self.calls.append((source, seconds, video_filter))
        return b"\xff\xd8jpeg"


@pytest.fixture
def fakes() -> dict[str, Any]:
    """The fake ports shared by the client fixture."""
    return {"reader": Reader(), "resolver": Resolver(), "grabber": Grabber()}


@pytest.fixture
def app(tmp_path: Path, fakes: dict[str, Any]) -> FastAPI:
    """App with a temporary data folder and every external port replaced by a fake."""
    application = create_app(Settings(data_dir=tmp_path / "data"))
    application.dependency_overrides[source_api.get_metadata_reader] = lambda: fakes["reader"]
    application.dependency_overrides[source_api.get_media_probe] = lambda: Probe()
    application.dependency_overrides[api.get_stream_resolver] = lambda: fakes["resolver"]
    application.dependency_overrides[api.get_frame_grabber] = lambda: fakes["grabber"]
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Test client with start-up (migrations) run."""
    with TestClient(app) as test_client:
        yield test_client


def choose_link(client: TestClient) -> str:
    """Make a 100 second landscape video the source and return its id."""
    response = client.post("/api/source/link", json={"url": "https://example.com/v"})
    assert response.status_code == 200
    return str(response.json()["id"])


def body(source_id: str, **changes: Any) -> dict[str, Any]:
    """A valid settings body for a 100 second video, with `changes` applied."""
    base: dict[str, Any] = {
        "source_id": source_id,
        "split_mode": "auto",
        "length_seconds": 30,
        "clip_count": 3,
        "start_from": 0,
        "manual_clips": [],
        "output_mode": "fit_blur",
        "crop_position": 50,
    }
    return {**base, **changes}


def test_nothing_saved_returns_null(client: TestClient) -> None:
    choose_link(client)
    assert client.get("/api/clip-settings").json() == {"settings": None}


def test_save_then_reload_returns_the_settings(client: TestClient) -> None:
    source_id = choose_link(client)
    saved = client.put("/api/clip-settings", json=body(source_id, clip_count=2))
    assert saved.status_code == 200
    assert client.get("/api/clip-settings").json()["settings"]["clip_count"] == 2


def test_settings_of_an_older_video_are_not_returned(client: TestClient) -> None:
    source_id = choose_link(client)
    client.put("/api/clip-settings", json=body(source_id))
    choose_link(client)
    assert client.get("/api/clip-settings").json() == {"settings": None}


def test_manual_clips_round_trip(client: TestClient) -> None:
    source_id = choose_link(client)
    manual = body(source_id, split_mode="manual", manual_clips=[{"start": 5, "end": 25}])
    assert client.put("/api/clip-settings", json=manual).status_code == 200
    assert client.get("/api/clip-settings").json()["settings"]["manual_clips"] == [
        {"start": 5, "end": 25}
    ]


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"clip_count": 9}, "bad_count"),
        ({"length_seconds": 0}, "bad_length"),
        ({"crop_position": 200}, "bad_crop_position"),
        ({"split_mode": "manual"}, "no_clips"),
        (
            {"split_mode": "manual", "manual_clips": [{"start": 90, "end": 120}]},
            "clip_out_of_range",
        ),
    ],
)
def test_invalid_settings_are_refused_with_a_code(
    client: TestClient, changes: dict[str, Any], code: str
) -> None:
    source_id = choose_link(client)
    response = client.put("/api/clip-settings", json=body(source_id, **changes))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


def test_saving_without_a_source_is_refused(client: TestClient) -> None:
    response = client.put("/api/clip-settings", json=body("nope"))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_source"


def test_vertical_modes_are_refused_for_a_vertical_file(client: TestClient, tmp_path: Path) -> None:
    video = tmp_path / "phone.mp4"
    video.write_bytes(b"x")
    source = client.post("/api/source/file", json={"path": str(video)}).json()
    assert source["is_vertical"] is True
    response = client.put("/api/clip-settings", json=body(source["id"], length_seconds=15))
    assert response.json()["error"]["code"] == "vertical_mode_on_vertical_source"
    original = body(source["id"], length_seconds=15, output_mode="original")
    assert client.put("/api/clip-settings", json=original).status_code == 200


def test_preview_frame_of_a_link_uses_the_resolved_stream(
    client: TestClient, fakes: dict[str, Any]
) -> None:
    choose_link(client)
    response = client.get("/api/preview/frame?seconds=12&mode=center_crop&position=25")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    source, seconds, video_filter = fakes["grabber"].calls[0]
    assert source.location == "https://cdn.example/video.mp4"
    assert seconds == 12
    assert "(iw-ow)*25/100" in video_filter
    assert fakes["resolver"].urls == ["https://example.com/v"]


def test_preview_frame_of_a_file_reads_the_file_in_place(
    client: TestClient, fakes: dict[str, Any], tmp_path: Path
) -> None:
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"x")
    client.post("/api/source/file", json={"path": str(video)})
    client.get("/api/preview/frame?seconds=1000&mode=original")
    source, seconds, _ = fakes["grabber"].calls[0]
    assert source.location == str(video)
    assert seconds == 59
    assert fakes["resolver"].urls == []


def test_preview_frame_errors(client: TestClient, fakes: dict[str, Any]) -> None:
    assert client.get("/api/preview/frame").status_code == 409
    choose_link(client)
    fakes["grabber"].error = PreviewError("boom")
    failed = client.get("/api/preview/frame")
    assert failed.status_code == 502
    assert failed.json()["error"] == {"code": "preview_failed", "detail": "boom"}
    assert client.get("/api/preview/frame?mode=weird").status_code == 422
    assert client.get("/api/preview/frame?position=101").status_code == 422


def test_framing_filters() -> None:
    assert framing_filter(OutputMode.ORIGINAL, 50, 270, 480) == "scale=-2:480"
    blur = framing_filter(OutputMode.FIT_BLUR, 50, 270, 480)
    assert "boxblur" in blur
    assert "overlay=(W-w)/2:(H-h)/2" in blur
    crop = framing_filter(OutputMode.CENTER_CROP, 0, 270, 480)
    assert crop.endswith("crop=270:480:(iw-ow)*0/100:0")
    follow = framing_filter(OutputMode.FOLLOW_PERSON, 0, 270, 480)
    assert follow.endswith("(iw-ow)*0/100:0")


def test_frame_command_seeks_before_the_input_and_sends_headers() -> None:
    command = build_frame_command(StreamLocation("http://x/v", {"Cookie": "a"}), 12.5, "scale=1:1")
    assert command.index("-ss") < command.index("-i")
    assert command[command.index("-headers") + 1] == "Cookie: a\r\n"
    assert command[command.index("-frames:v") + 1] == "1"
    local = build_frame_command(StreamLocation("C:/v.mp4"), 0, "scale=1:1")
    assert "-headers" not in local


def test_stream_from_info_prefers_the_video_format() -> None:
    info = {
        "requested_formats": [
            {"vcodec": "none", "url": "audio"},
            {"vcodec": "avc1", "url": "video", "http_headers": {"A": "b"}},
        ]
    }
    assert stream_from_info(info) == StreamLocation("video", {"A": "b"})
    assert stream_from_info({"url": "single", "http_headers": {}}).location == "single"
    for empty in (None, {}, {"url": ""}):
        with pytest.raises(SourceError) as caught:
            stream_from_info(empty)
        assert caught.value.code is SourceErrorCode.UNAVAILABLE


def test_frame_size_comes_from_metadata_or_formats() -> None:
    from app.domain.source import source_from_info

    direct = source_from_info("a", "u", {"title": "t", "width": 720, "height": 1280})
    assert direct.is_vertical
    from_formats = source_from_info(
        "a",
        "u",
        {"formats": [{"vcodec": "x", "width": 640, "height": 360}, {"vcodec": "none"}]},
    )
    assert (from_formats.width, from_formats.height, from_formats.is_vertical) == (640, 360, False)
    assert source_from_info("a", "u", {}).is_vertical is False


def test_probe_reports_the_size_a_person_sees() -> None:
    import json

    from app.infrastructure.media_probe import parse_probe_output

    def info(stream: dict[str, Any]) -> MediaFileInfo:
        """Probe result of one video stream with these properties."""
        stream = {"codec_type": "video", "width": 1920, "height": 1080, **stream}
        return parse_probe_output(json.dumps({"format": {"duration": "9"}, "streams": [stream]}))

    assert (info({}).width, info({}).height) == (1920, 1080)
    assert (info({"tags": {"rotate": "90"}}).width, info({"tags": {"rotate": "90"}}).height) == (
        1080,
        1920,
    )
    turned = info({"side_data_list": [{"rotation": -90}]})
    assert (turned.width, turned.height) == (1080, 1920)
