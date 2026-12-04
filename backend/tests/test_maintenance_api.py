"""Housekeeping through the API: temporary files, start-up clean-up, history (fakes only)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import source as source_api
from app.config import Settings
from app.main import create_app
from tests.job_fakes import make_engine, make_runtime
from tests.test_jobs_api import Probe, Reader, app, client, disk, prepare, wait_idle

__all__ = ["app", "client", "disk"]  # fixtures shared with the jobs API tests


def put(path: Path, content: bytes = b"12345") -> Path:
    """Write a small file, creating its folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def data_of(app: FastAPI) -> Path:
    """The data folder of the test app."""
    settings: Settings = app.state.settings
    return settings.data_dir


def test_clearing_frees_temporary_files_and_keeps_clips(client: TestClient, app: FastAPI) -> None:
    data = data_of(app)
    output = app.state.runtime.folders.output
    temporary = [
        put(data / "temp" / "job" / "section.mp4"),
        put(data / "thumbnails" / "source_x.jpg"),
        put(data / "cache" / "youtube_abc.f137.mp4.part"),
        put(output / "talk_clip2.mp4.part"),
    ]
    clip = put(output / "talk_clip1.mp4")
    kept = put(data / "cache" / "youtube_abc.mp4", b"1234567")
    assert client.get("/api/temporary-files").json() == {"temporary_bytes": 20, "kept_bytes": 7}
    cleared = client.post("/api/temporary-files/clear", json={}).json()
    assert cleared == {"freed_bytes": 20, "temporary_bytes": 0, "kept_bytes": 7}
    assert not any(path.exists() for path in temporary)
    assert clip.exists() and kept.exists()


def test_kept_downloads_go_only_when_asked(client: TestClient, app: FastAPI) -> None:
    kept = put(data_of(app) / "cache" / "youtube_abc.mp4", b"1234567")
    cleared = client.post("/api/temporary-files/clear", json={"include_kept": True}).json()
    assert cleared["freed_bytes"] == 7 and not kept.exists()


def test_nothing_is_cleared_or_updated_while_a_job_waits(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    app.state.runtime.worker.stop()  # the job stays queued
    assert client.post("/api/jobs").status_code == 201
    temporary = put(data_of(app) / "temp" / "x")
    for path, body in (("/api/temporary-files/clear", {}), ("/api/tools/yt-dlp/update", None)):
        refused = client.post(path, json=body)
        assert refused.status_code == 409
        assert refused.json()["error"]["code"] == "busy"
    assert temporary.exists()


def test_start_up_removes_pictures_nobody_shows(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    engine = make_engine(tmp_path / "data", settings.db_path)
    orphan = put(settings.thumbnails_dir / "gone_1.jpg")
    half = put(settings.models_dir / "faster-whisper-base" / "model.bin.part")
    model = put(settings.models_dir / "faster-whisper-base" / "config.json")
    with TestClient(create_app(settings, make_runtime(engine))):
        assert not orphan.exists() and not half.exists()
        assert model.exists()


def test_start_up_keeps_the_pictures_of_finished_clips(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    first = create_app(settings, make_runtime(make_engine(tmp_path / "data", settings.db_path)))
    first.dependency_overrides[source_api.get_metadata_reader] = lambda: Reader()
    first.dependency_overrides[source_api.get_media_probe] = lambda: Probe()
    with TestClient(first) as running:
        source_id = prepare(running)
        job_id = running.post("/api/jobs").json()["id"]
        wait_idle(first)
    shown = put(settings.thumbnails_dir / f"{job_id}_1.jpg")
    source = put(settings.thumbnails_dir / f"source_{source_id}.jpg")
    again = create_app(settings, make_runtime(make_engine(tmp_path / "data", settings.db_path)))
    with TestClient(again):
        assert shown.exists() and source.exists()


def test_the_history_lists_the_newest_job_first(client: TestClient, app: FastAPI) -> None:
    assert client.get("/api/jobs").json() == {"jobs": []}
    prepare(client)
    first = client.post("/api/jobs").json()["id"]
    wait_idle(app)
    second = client.post("/api/jobs").json()["id"]
    wait_idle(app)
    history = client.get("/api/jobs").json()["jobs"]
    assert [job["id"] for job in history] == [second, first]
    assert history[0]["clips"][0]["status"] == "done"


def test_a_job_for_a_video_another_tab_replaced_is_refused(client: TestClient) -> None:
    prepare(client)
    refused = client.post("/api/jobs", json={"source_id": "an-older-video"})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "no_source"


def test_two_requests_at_once_make_one_job(client: TestClient, app: FastAPI) -> None:
    source_id = prepare(client)
    app.state.runtime.worker.stop()
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(
            pool.map(
                lambda _: client.post("/api/jobs", json={"source_id": source_id}).status_code,
                range(2),
            )
        )
    assert codes == [201, 409]
