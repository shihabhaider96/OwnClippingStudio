"""Tests for the jobs HTTP API: start, read, progress stream, cancel, disk check, settings."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import source as source_api
from app.application.source_ports import MediaFileInfo
from app.config import Settings
from app.main import create_app
from tests.job_fakes import FakeDisk, make_engine, make_runtime


class Reader:
    """Canned metadata reader: a one hour video."""

    def read(self, url: str) -> dict[str, Any]:
        """Metadata of an hour-long video."""
        return {
            "title": "My Talk",
            "duration": 3600,
            "width": 1920,
            "height": 1080,
            "live_status": "not_live",
            "formats": [{"vcodec": "avc1", "height": 1080, "width": 1920}],
        }


class Probe:
    """Canned file probe."""

    def probe(self, path: str) -> MediaFileInfo:
        """Every file is a landscape minute."""
        return MediaFileInfo(60.0, True, 1920, 1080)


@pytest.fixture
def disk() -> FakeDisk:
    """The free space the test chooses."""
    return FakeDisk()


@pytest.fixture
def app(tmp_path: Path, disk: FakeDisk) -> FastAPI:
    """App with a temp data folder and a worker around fake ports."""
    settings = Settings(data_dir=tmp_path / "data")
    # The engine's fakes write into the app's own folders and database.
    engine = make_engine(tmp_path / "data", settings.db_path)
    application = create_app(settings, make_runtime(engine, disk))
    application.state.engine = engine
    application.dependency_overrides[source_api.get_metadata_reader] = lambda: Reader()
    application.dependency_overrides[source_api.get_media_probe] = lambda: Probe()
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Test client with start-up (migrations, worker) run."""
    with TestClient(app) as test_client:
        yield test_client


def prepare(client: TestClient, clip_count: int = 2, output: str = "fit_blur") -> str:
    """Choose a one hour video and save clip settings; returns the source id."""
    source = client.post("/api/source/link", json={"url": "https://a.com/v"}).json()
    body = {
        "source_id": source["id"],
        "split_mode": "auto",
        "length_seconds": 30,
        "clip_count": clip_count,
        "start_from": 0,
        "manual_clips": [],
        "output_mode": output,
        "crop_position": 50,
    }
    assert client.put("/api/clip-settings", json=body).status_code == 200
    return str(source["id"])


def wait_idle(app: FastAPI) -> None:
    """Block until the worker finished its queue."""
    assert app.state.runtime.worker.wait_until_idle(15)


def test_start_job_makes_the_clips_in_the_background(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    response = client.post("/api/jobs")
    assert response.status_code == 201
    started = response.json()
    assert started["title"] == "My Talk"
    assert [clip["start"] for clip in started["clips"]] == [0, 30]
    assert started["download_mode"] == "sections"
    wait_idle(app)
    job = client.get(f"/api/jobs/{started['id']}").json()
    assert job["status"] == "done"
    assert [clip["status"] for clip in job["clips"]] == ["done", "done"]
    assert job["progress"]["percent"] == 100
    latest = client.get("/api/jobs/latest").json()["job"]
    assert latest["id"] == started["id"]
    assert len(app.state.engine.renderer.requests) == 2


def test_latest_is_null_before_any_job(client: TestClient) -> None:
    assert client.get("/api/jobs/latest").json() == {"job": None}


def test_start_needs_a_video_and_saved_settings(client: TestClient) -> None:
    assert client.post("/api/jobs").json()["error"]["code"] == "no_source"
    client.post("/api/source/link", json={"url": "https://a.com/v"})
    refused = client.post("/api/jobs")
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "no_settings"


def test_only_one_job_at_a_time(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    runtime = app.state.runtime
    runtime.worker.stop()  # nothing runs, so the first job stays queued
    assert client.post("/api/jobs").status_code == 201
    second = client.post("/api/jobs")
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "job_running"


def test_a_job_that_does_not_fit_on_the_disk_is_refused_with_the_numbers(
    client: TestClient, disk: FakeDisk
) -> None:
    prepare(client)
    disk.free = 1000
    refused = client.post("/api/jobs")
    assert refused.status_code == 507
    error = refused.json()["error"]
    assert error["code"] == "not_enough_space"
    needed = dict(part.split("=") for part in error["detail"].split(";"))
    assert int(needed["needed"]) > 1000 and needed["free"] == "1000"
    assert client.get("/api/jobs/latest").json() == {"job": None}  # nothing was created


def test_many_clips_use_one_full_download(client: TestClient, app: FastAPI) -> None:
    prepare(client, clip_count=20)
    started = client.post("/api/jobs").json()
    assert started["download_mode"] == "full"
    wait_idle(app)
    assert len(app.state.engine.downloader.full) == 1


def test_keep_downloads_setting_defaults_off_and_forces_a_full_download(
    client: TestClient, app: FastAPI
) -> None:
    defaults = {"keep_downloads": False, "my_language": "auto", "hide_bad_words": True}
    assert client.get("/api/app-settings").json() == defaults
    changed = client.put("/api/app-settings", json={"keep_downloads": True}).json()
    assert changed == {**defaults, "keep_downloads": True}
    prepare(client)
    started = client.post("/api/jobs").json()
    assert started["download_mode"] == "full" and started["keep_downloads"] is True
    wait_idle(app)
    assert any(
        path.name.startswith("youtube_") or path.name.startswith("url_")
        for path in app.state.engine.folders.cache.iterdir()
    )
    again = client.post("/api/jobs").json()
    assert again["download_mode"] == "cached"
    wait_idle(app)
    assert len(app.state.engine.downloader.full) == 1  # the second job needed no new download


def test_events_stream_ends_with_the_final_state(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    started = client.post("/api/jobs").json()
    wait_idle(app)
    with client.stream("GET", f"/api/jobs/{started['id']}/events") as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        lines = [line for line in response.iter_lines() if line.startswith("data: ")]
    last = json.loads(lines[-1].removeprefix("data: "))
    assert last["status"] == "done" and last["percent"] == 100 and last["clip_count"] == 2


def test_events_for_an_unknown_job_is_404(client: TestClient) -> None:
    assert client.get("/api/jobs/nope/events").status_code == 404
    assert client.get("/api/jobs/nope").json()["error"]["code"] == "job_not_found"
    assert client.post("/api/jobs/nope/cancel").status_code == 404


def test_cancel_a_waiting_job(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    app.state.runtime.worker.stop()
    started = client.post("/api/jobs").json()
    cancelled = client.post(f"/api/jobs/{started['id']}/cancel").json()
    assert cancelled["status"] == "cancelled"
    assert {clip["status"] for clip in cancelled["clips"]} == {"cancelled"}
    assert client.post("/api/jobs").status_code == 201  # a new job may start now


def test_the_language_and_the_masking_are_remembered_and_changed_one_by_one(
    client: TestClient,
) -> None:
    changed = client.put("/api/app-settings", json={"my_language": "ur"}).json()
    assert changed == {"keep_downloads": False, "my_language": "ur", "hide_bad_words": True}
    off = client.put("/api/app-settings", json={"hide_bad_words": False}).json()
    assert (off["my_language"], off["hide_bad_words"]) == ("ur", False)
    assert client.get("/api/app-settings").json() == off
    assert client.put("/api/app-settings", json={"my_language": "klingon"}).status_code == 422


def test_a_finished_clip_reports_its_real_length(client: TestClient, app: FastAPI) -> None:
    source_id = prepare(client)
    style = {
        "source_id": source_id,
        "intro": "title_card",
        "outro": "none",
        "intro_text": "",
        "outro_text": "",
    }
    assert client.put("/api/style", json=style).status_code == 200
    job = client.post("/api/jobs").json()
    wait_idle(app)
    clips = client.get(f"/api/jobs/{job['id']}").json()["clips"]
    # The title card adds to the 30 seconds of the clip.
    assert all(clip["length_seconds"] > 30 for clip in clips)
    plain = client.put("/api/style", json={**style, "intro": "none"})
    assert plain.status_code == 200
    job = client.post("/api/jobs").json()
    wait_idle(app)
    clips = client.get(f"/api/jobs/{job['id']}").json()["clips"]
    assert [clip["length_seconds"] for clip in clips] == [30.0, 30.0]
