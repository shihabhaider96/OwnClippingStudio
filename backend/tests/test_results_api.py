"""Tests for the Results features: clip files, thumbnails, delete, retry, open folder, storage."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import source as source_api
from app.application.result_use_cases import ReadStorage
from app.config import Settings
from app.domain.job import ClipStatus
from app.infrastructure.job_repository import SqliteJobRepository
from app.main import create_app
from tests.job_fakes import (
    Engine,
    FakeDisk,
    FakeOpener,
    link_source,
    make_engine,
    make_job,
    make_runtime,
)
from tests.test_jobs_api import Probe, Reader, prepare, wait_idle


def build_app(data: Path, disk: FakeDisk | None = None) -> tuple[FastAPI, Engine]:
    """An app on the data folder `data`, with fake ports."""
    settings = Settings(data_dir=data)
    engine = make_engine(data, settings.db_path)
    runtime = make_runtime(engine, disk)
    application = create_app(settings, runtime)
    application.dependency_overrides[source_api.get_metadata_reader] = lambda: Reader()
    application.dependency_overrides[source_api.get_media_probe] = lambda: Probe()
    return application, engine


@pytest.fixture
def app(tmp_path: Path) -> FastAPI:
    """App with a temporary data folder."""
    application, engine = build_app(tmp_path / "data")
    application.state.engine = engine
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Test client with start-up run."""
    with TestClient(app) as test_client:
        yield test_client


def finished_job(client: TestClient, app: FastAPI, clips: int = 2) -> dict[str, object]:
    """Make a job with `clips` clips and wait until it is done."""
    prepare(client, clip_count=clips)
    job = client.post("/api/jobs").json()
    wait_idle(app)
    return client.get(f"/api/jobs/{job['id']}").json()  # type: ignore[no-any-return]


def test_finished_clips_report_their_size(client: TestClient, app: FastAPI) -> None:
    job = finished_job(client, app)
    assert [clip["size_bytes"] for clip in job["clips"]] == [4, 4]  # type: ignore[attr-defined]
    assert not any(clip["file_missing"] for clip in job["clips"])  # type: ignore[attr-defined]


def test_a_clip_can_be_played_with_range_requests_and_downloaded(
    client: TestClient, app: FastAPI
) -> None:
    job = finished_job(client, app)
    url = f"/api/jobs/{job['id']}/clips/1/file"
    played = client.get(url)
    assert played.status_code == 200 and played.content == b"clip"
    assert played.headers["content-type"] == "video/mp4"
    assert "attachment" not in played.headers.get("content-disposition", "")
    part = client.get(url, headers={"Range": "bytes=1-2"})
    assert part.status_code == 206 and part.content == b"li"
    saved = client.get(url, params={"download": "true"})
    assert saved.headers["content-disposition"].startswith("attachment")
    assert "My%20Talk_clip1.mp4" in saved.headers["content-disposition"]


def test_clip_files_are_only_served_for_finished_clips_of_known_jobs(
    client: TestClient, app: FastAPI
) -> None:
    job = finished_job(client, app)
    assert (
        client.get(f"/api/jobs/{job['id']}/clips/9/file").json()["error"]["code"]
        == "clip_not_found"
    )
    assert client.get("/api/jobs/nope/clips/1/file").status_code == 404


def test_a_clip_outside_the_output_folder_is_never_served(
    client: TestClient, app: FastAPI, tmp_path: Path
) -> None:
    job = finished_job(client, app)
    secret = tmp_path / "secret.txt"
    secret.write_text("private")
    repo = SqliteJobRepository(app.state.settings.db_path)
    stored = repo.get(str(job["id"]))
    assert stored is not None
    stored.clips[0].output_path = str(secret)
    repo.save_clip(stored.clips[0])
    refused = client.get(f"/api/jobs/{job['id']}/clips/1/file")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "clip_not_ready"


def test_a_file_removed_by_hand_is_reported_as_missing(client: TestClient, app: FastAPI) -> None:
    job = finished_job(client, app)
    Path(job["clips"][0]["output_path"]).unlink()  # type: ignore[index]
    again = client.get(f"/api/jobs/{job['id']}").json()
    assert again["clips"][0]["file_missing"] is True
    assert again["clips"][0]["size_bytes"] is None
    assert client.get(f"/api/jobs/{job['id']}/clips/1/file").status_code == 409


def test_thumbnail_is_a_jpeg_or_404(client: TestClient, app: FastAPI) -> None:
    job = finished_job(client, app)
    picture = client.get(f"/api/jobs/{job['id']}/clips/1/thumbnail")
    assert picture.status_code == 200 and picture.headers["content-type"] == "image/jpeg"
    assert app.state.runtime.thumbnails.made == [f"{job['id']}_1"]
    assert app.state.runtime.thumbnails.asked == [(30.0, 0.5)]  # the middle of a 30 s clip
    app.state.runtime.thumbnails.fail = True
    assert client.get(f"/api/jobs/{job['id']}/clips/2/thumbnail").status_code == 404


def test_delete_removes_the_file_and_keeps_the_numbering(client: TestClient, app: FastAPI) -> None:
    job = finished_job(client, app)
    path = Path(job["clips"][0]["output_path"])  # type: ignore[index]
    deleted = client.delete(f"/api/jobs/{job['id']}/clips/1")
    assert deleted.status_code == 200
    body = deleted.json()
    assert [clip["status"] for clip in body["clips"]] == ["deleted", "done"]
    assert body["clips"][0]["output_path"] is None
    assert not path.exists()
    assert Path(job["clips"][1]["output_path"]).exists()  # type: ignore[index]
    assert app.state.runtime.thumbnails.forgotten == [f"{job['id']}_1"]
    assert body["status"] == "done"
    again = client.delete(f"/api/jobs/{job['id']}/clips/1")
    assert again.status_code == 409 and again.json()["error"]["code"] == "clip_not_ready"
    assert client.delete(f"/api/jobs/{job['id']}/clips/7").status_code == 404


def test_delete_never_touches_files_outside_the_output_folder(
    client: TestClient, app: FastAPI, tmp_path: Path
) -> None:
    job = finished_job(client, app)
    other = tmp_path / "mine.mp4"
    other.write_bytes(b"keep me")
    repo = SqliteJobRepository(app.state.settings.db_path)
    stored = repo.get(str(job["id"]))
    assert stored is not None
    stored.clips[0].output_path = str(other)
    repo.save_clip(stored.clips[0])
    client.delete(f"/api/jobs/{job['id']}/clips/1")
    assert other.read_bytes() == b"keep me"


def test_a_failed_clip_can_be_retried_and_finished_clips_stay(
    client: TestClient, app: FastAPI
) -> None:
    app.state.engine.renderer.fail_on = {1}
    job = finished_job(client, app)
    assert [clip["status"] for clip in job["clips"]] == ["failed", "done"]  # type: ignore[attr-defined]
    made_before = len(app.state.engine.renderer.requests)
    retried = client.post(f"/api/jobs/{job['id']}/clips/1/retry")
    assert retried.status_code == 200 and retried.json()["status"] == "queued"
    wait_idle(app)
    after = client.get(f"/api/jobs/{job['id']}").json()
    assert after["status"] == "done"
    assert [clip["status"] for clip in after["clips"]] == ["done", "done"]
    assert after["clips"][0]["error"] is None
    assert len(app.state.engine.renderer.requests) == made_before + 1  # only clip 1 again


def test_retry_all_failed_and_nothing_to_retry(client: TestClient, app: FastAPI) -> None:
    app.state.engine.renderer.fail_on = {1, 2}
    job = finished_job(client, app)
    assert job["status"] == "failed"
    assert client.post(f"/api/jobs/{job['id']}/retry").status_code == 200
    wait_idle(app)
    after = client.get(f"/api/jobs/{job['id']}").json()
    assert [clip["status"] for clip in after["clips"]] == ["done", "done"]
    nothing = client.post(f"/api/jobs/{job['id']}/retry")
    assert nothing.status_code == 409 and nothing.json()["error"]["code"] == "nothing_to_retry"


def test_retry_is_refused_while_another_job_works(client: TestClient, app: FastAPI) -> None:
    app.state.engine.renderer.fail_on = {1}
    job = finished_job(client, app)
    app.state.runtime.worker.stop()
    assert client.post("/api/jobs").status_code == 201  # a new job waits in the queue
    refused = client.post(f"/api/jobs/{job['id']}/clips/1/retry")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "job_running"


def test_a_deleted_clip_is_not_made_again_by_a_retry(client: TestClient, app: FastAPI) -> None:
    app.state.engine.renderer.fail_on = {2}
    job = finished_job(client, app)
    client.delete(f"/api/jobs/{job['id']}/clips/1")
    client.post(f"/api/jobs/{job['id']}/clips/2/retry")
    wait_idle(app)
    after = client.get(f"/api/jobs/{job['id']}").json()
    assert [clip["status"] for clip in after["clips"]] == ["deleted", "done"]


def test_open_folder_opens_the_output_folder_and_highlights_a_clip(
    client: TestClient, app: FastAPI
) -> None:
    job = finished_job(client, app)
    opener: FakeOpener = app.state.runtime.opener
    assert client.post(f"/api/jobs/{job['id']}/open-folder").status_code == 204
    assert (
        client.post(f"/api/jobs/{job['id']}/open-folder", params={"position": 2}).status_code == 204
    )
    folder = app.state.runtime.folders.output
    assert opener.opened[0] == (folder, None)
    assert opener.opened[1] == (folder, Path(job["clips"][1]["output_path"]))  # type: ignore[index]
    client.delete(f"/api/jobs/{job['id']}/clips/2")
    client.post(f"/api/jobs/{job['id']}/open-folder", params={"position": 2})
    assert opener.opened[2] == (folder, None)  # the file is gone: just the folder
    assert (
        client.post(f"/api/jobs/{job['id']}/open-folder", params={"position": 9}).status_code == 404
    )


def test_storage_shows_free_space_and_todays_clips(
    tmp_path: Path,
) -> None:
    disk = FakeDisk(free=5 * 1024**3)
    application, _ = build_app(tmp_path / "data", disk)
    with TestClient(application) as client:
        assert client.get("/api/storage").json()["today_bytes"] == 0
        job = finished_job(client, application, clips=2)
        info = client.get("/api/storage").json()
        assert info["free_bytes"] == 5 * 1024**3
        assert info["today_bytes"] == 8 and info["today_clips"] == 2
        assert info["output_dir"].endswith("out")
        client.delete(f"/api/jobs/{job['id']}/clips/1")
        assert client.get("/api/storage").json()["today_bytes"] == 4


def test_storage_ignores_clips_from_before_today(tmp_path: Path) -> None:
    application, engine = build_app(tmp_path / "data")
    with TestClient(application):
        repo = SqliteJobRepository(application.state.settings.db_path)
        old = make_job(link_source(), [(0, 30)], job_id="old")
        old.created_at = "2020-01-01T10:00:00+00:00"
        old.clips[0].status = ClipStatus.DONE
        engine.folders.output.mkdir(parents=True, exist_ok=True)
        file = engine.folders.output / "old.mp4"
        file.write_bytes(b"x" * 100)
        old.clips[0].output_path = str(file)
        repo.create(old)
        repo.save_clip(old.clips[0])
        info = ReadStorage(repo, engine.folders, FakeDisk()).execute()
        assert info.today_bytes == 0 and info.today_clips == 0


def test_everything_survives_a_backend_restart(tmp_path: Path) -> None:
    data = tmp_path / "data"
    first, _ = build_app(data)
    with TestClient(first) as client:
        job = finished_job(client, first)
        client.delete(f"/api/jobs/{job['id']}/clips/1")
    second, _ = build_app(data)  # a new process on the same data folder
    with TestClient(second) as client:
        latest = client.get("/api/jobs/latest").json()["job"]
        assert latest["id"] == job["id"] and latest["status"] == "done"
        assert [clip["status"] for clip in latest["clips"]] == ["deleted", "done"]
        assert latest["clips"][1]["size_bytes"] == 4
        assert client.get(f"/api/jobs/{job['id']}/clips/2/file").content == b"clip"


def test_a_job_interrupted_by_a_restart_continues_and_keeps_its_results(tmp_path: Path) -> None:
    data = tmp_path / "data"
    first, _ = build_app(data)
    with TestClient(first) as client:
        prepare(client, clip_count=2)
        client.app.state.runtime.worker.stop()  # type: ignore[attr-defined]
        job = client.post("/api/jobs").json()  # queued, never run: like a crash right after Create
    second, _ = build_app(data)
    with TestClient(second) as client:
        wait_idle(second)
        done = client.get(f"/api/jobs/{job['id']}").json()
        assert done["status"] == "done"
