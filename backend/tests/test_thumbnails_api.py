"""Shorts thumbnails through the API: made with every clip, changed, downloaded and removed."""

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.job_ports import StepFailedError
from tests.test_results_api import app, client, finished_job

__all__ = ["app", "client"]


def thumbnails(client: TestClient, job_id: str) -> list[dict[str, Any]]:
    """The thumbnail list of a job."""
    answer = client.get(f"/api/jobs/{job_id}/shorts-thumbnails")
    assert answer.status_code == 200
    return answer.json()["items"]  # type: ignore[no-any-return]


def wait_until_made(client: TestClient, job_id: str) -> list[dict[str, Any]]:
    """Wait for the thumbnail thread."""
    for _ in range(200):
        answer = client.get(f"/api/jobs/{job_id}/shorts-thumbnails").json()
        if not answer["busy"]:
            return answer["items"]  # type: ignore[no-any-return]
        time.sleep(0.05)
    raise AssertionError("still busy")


def clip_path(client: TestClient, job_id: str, position: int = 1) -> Path:
    """The file of a clip."""
    job = client.get(f"/api/jobs/{job_id}").json()
    return Path(job["clips"][position - 1]["output_path"])


@pytest.fixture
def job_id(client: TestClient, app: FastAPI) -> Iterator[str]:
    """A finished job with two clips."""
    yield str(finished_job(client, app)["id"])


def test_every_clip_gets_a_thumbnail_next_to_it(client: TestClient, job_id: str) -> None:
    items = thumbnails(client, job_id)
    assert [item["status"] for item in items] == ["ready", "ready"]
    assert items[0]["default_text"] == "My Talk"
    assert items[0]["frame_count"] >= 3
    clip = clip_path(client, job_id)
    assert clip.with_name(f"{clip.stem}_thumbnail.jpg").is_file()


def test_the_picture_and_the_frames_can_be_fetched(client: TestClient, job_id: str) -> None:
    base = f"/api/jobs/{job_id}/clips/1/shorts-thumbnail"
    download = client.get(f"{base}?download=true")
    assert download.content == b"jpeg"
    assert "attachment" in download.headers["content-disposition"]
    assert "_thumbnail.jpg" in download.headers["content-disposition"]
    assert client.get(f"{base}/frames/0").content == b"frame"
    assert client.get(f"{base}/frames/9").status_code == 404


def test_a_change_draws_the_picture_again(client: TestClient, app: FastAPI, job_id: str) -> None:
    body = {"frame": 1, "template": "boxed", "text": "Shit happens", "highlight": 1}
    answer = client.put(f"/api/jobs/{job_id}/clips/1/shorts-thumbnail", json=body).json()
    assert (answer["template"], answer["version"], answer["highlight"]) == ("boxed", 2, 1)
    drawn = app.state.runtime.shorts._renderer.drawn[-1]
    # Bad words are masked on the picture, as in captions.
    assert drawn[1] == ["S***", "HAPPENS"]
    body["frame"] = 40
    wrong = client.put(f"/api/jobs/{job_id}/clips/1/shorts-thumbnail", json=body)
    assert wrong.status_code == 422


def test_a_failed_drawing_is_reported(client: TestClient, app: FastAPI, job_id: str) -> None:
    app.state.runtime.shorts._renderer.error = StepFailedError("render_failed", "boom")
    body = {"frame": 0, "template": "big_top", "text": "", "highlight": None}
    answer = client.put(f"/api/jobs/{job_id}/clips/1/shorts-thumbnail", json=body)
    assert answer.json()["error"]["code"] == "thumbnail_render_failed"


def test_deleting_a_clip_removes_its_thumbnail(client: TestClient, job_id: str) -> None:
    clip = clip_path(client, job_id)
    picture = clip.with_name(f"{clip.stem}_thumbnail.jpg")
    client.delete(f"/api/jobs/{job_id}/clips/1")
    assert not picture.exists()
    assert [item["position"] for item in thumbnails(client, job_id)] == [2]


def test_a_failure_does_not_fail_the_clip_and_can_be_tried_again(
    client: TestClient, app: FastAPI
) -> None:
    analyzer = app.state.runtime.shorts._analyzer
    analyzer.error = StepFailedError("no_video", "broken")
    job = finished_job(client, app, clips=2)
    identifier = str(job["id"])
    assert [clip["status"] for clip in job["clips"]] == ["done", "done"]  # type: ignore[attr-defined]
    analyzer.error = None
    client.post(f"/api/jobs/{identifier}/shorts-thumbnails")
    assert [item["status"] for item in wait_until_made(client, identifier)] == ["ready", "ready"]


def test_older_clips_get_thumbnails_on_request(
    client: TestClient, app: FastAPI, job_id: str
) -> None:
    jobs = app.state.runtime.shorts._jobs
    for clip in jobs.get(job_id).clips:
        app.state.runtime.shorts.forget(clip.id, Path(clip.output_path))
    assert [item["status"] for item in thumbnails(client, job_id)] == ["none", "none"]
    answer = client.post(f"/api/jobs/{job_id}/shorts-thumbnails")
    assert answer.status_code == 200
    assert [item["status"] for item in wait_until_made(client, job_id)] == ["ready", "ready"]
    with client.stream("GET", f"/api/jobs/{job_id}/shorts-thumbnails/events") as stream:
        assert '"busy":false' in "".join(stream.iter_text())


def test_unknown_jobs_and_clips_are_refused(client: TestClient, job_id: str) -> None:
    assert client.get("/api/jobs/none/shorts-thumbnails").status_code == 404
    assert (
        client.post(f"/api/jobs/{job_id}/shorts-thumbnails", json={"position": 9}).status_code
        == 404
    )
    assert client.get(f"/api/jobs/{job_id}/clips/9/shorts-thumbnail").status_code == 404
