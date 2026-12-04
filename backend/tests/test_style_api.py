"""Tests for the Style API, the preview service and the style stored with a job (fakes only)."""

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.job_ports import CancelToken, ProgressCallback, RenderRequest
from app.domain.clip_style import ClipStyle
from app.domain.part_numbering import PartNumbering
from app.domain.template_catalog import IntroTemplate, OutroTemplate
from app.infrastructure.job_repository import SqliteJobRepository
from tests.job_fakes import FakeRenderer
from tests.test_jobs_api import app, client, disk, prepare, wait_idle

__all__ = ["app", "client", "disk"]  # fixtures shared with the jobs API tests


NO_CAPTIONS = {
    "template": "none",
    "position": "bottom",
    "size": "medium",
    "highlight": "yellow",
    "source": "auto",
    "language": "auto",
    "save_subtitle_file": False,
    "quality": "fast",
}


def style_body(source_id: str, **changes: Any) -> dict[str, Any]:
    """A style as the frontend sends it, with changes."""
    return {
        "source_id": source_id,
        "intro": "hook_text",
        "outro": "part_teaser",
        "intro_text": "Look",
        "outro_text": "",
        "captions": NO_CAPTIONS,
        "ai_hook": True,
        "cold_open": False,
        **changes,
    }


def start_preview(client: TestClient, source_id: str, part: str = "intro", **changes: Any) -> Any:
    """Ask for a preview of one part."""
    return client.post(
        "/api/style/preview", json={"part": part, "style": style_body(source_id, **changes)}
    )


def finished(client: TestClient, preview_id: str) -> dict[str, Any]:
    """Follow the preview's event stream to its last state."""
    text = client.get(f"/api/style/preview/{preview_id}/events").text
    states = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]
    return dict(states[-1])


class HeldRenderer(FakeRenderer):
    """Renders only once it is cancelled or released."""

    def __init__(self) -> None:
        """Start unreleased."""
        super().__init__()
        self.release = False

    def render(
        self, request: RenderRequest, on_progress: ProgressCallback, cancel: CancelToken
    ) -> None:
        """Keep rendering until released or cancelled."""
        self.requests.append(request)
        request.output_path.write_bytes(b"half")
        while not self.release:
            cancel.raise_if_cancelled()
            time.sleep(0.01)
        request.output_path.write_bytes(b"preview")


def hold_previews(app: FastAPI) -> HeldRenderer:
    """Make previews wait until the test lets them go."""
    renderer = HeldRenderer()
    app.state.runtime.previews._renderer = renderer
    return renderer


def wait_for(condition: Any) -> None:
    """Wait until the condition holds."""
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


@pytest.fixture
def source_id(client: TestClient) -> Iterator[str]:
    """A chosen video with three clips."""
    yield prepare(client, clip_count=3)


def test_the_style_is_saved_for_the_video(client: TestClient, source_id: str) -> None:
    assert client.get("/api/style").json() == {"style": None}
    body = style_body(source_id)
    assert client.put("/api/style", json=body).status_code == 200
    assert client.get("/api/style").json() == {"style": body}


def test_a_new_video_starts_without_a_style(client: TestClient, source_id: str) -> None:
    client.put("/api/style", json=style_body(source_id))
    client.post("/api/source/link", json={"url": "https://a.com/other"})
    assert client.get("/api/style").json() == {"style": None}


def test_bad_styles_are_refused(client: TestClient, source_id: str) -> None:
    long = client.put("/api/style", json=style_body(source_id, intro_text="x" * 41))
    assert (long.status_code, long.json()["error"]["code"]) == (422, "text_too_long")
    other = client.put("/api/style", json=style_body("someone-else"))
    assert (other.status_code, other.json()["error"]["code"]) == (409, "no_source")
    assert client.put("/api/style", json=style_body(source_id, intro="spin")).status_code == 422


def test_the_job_keeps_the_style_and_numbers_the_parts_even_after_a_retry(
    client: TestClient, app: FastAPI, source_id: str
) -> None:
    client.put("/api/style", json=style_body(source_id))
    engine = app.state.engine
    engine.renderer.fail_on = {2}
    job_id = client.post("/api/jobs").json()["id"]
    wait_idle(app)
    expected = ClipStyle(IntroTemplate.HOOK_TEXT, OutroTemplate.PART_TEASER, "Look", "")
    # Read from the database: the style survives a restart with the job.
    stored = SqliteJobRepository(app.state.settings.db_path).get(job_id)
    assert stored is not None and stored.style == expected
    # Changing the choice later does not change a job that exists.
    client.put("/api/style", json=style_body(source_id, intro="none", outro="none"))
    assert client.post(f"/api/jobs/{job_id}/clips/2/retry").status_code == 200
    wait_idle(app)
    requests = engine.renderer.requests
    assert all(request.style == expected for request in requests)
    assert [request.numbering for request in requests] == [
        PartNumbering(1, 3),
        PartNumbering(2, 3),
        PartNumbering(3, 3),
        PartNumbering(2, 3),
    ]


def test_a_job_without_a_saved_style_has_none(
    client: TestClient, app: FastAPI, source_id: str
) -> None:
    client.post("/api/jobs")
    wait_idle(app)
    assert app.state.engine.renderer.requests[0].style.is_none


def test_the_intro_preview_renders_the_first_five_seconds_small(
    client: TestClient, app: FastAPI, source_id: str
) -> None:
    response = start_preview(client, source_id)
    assert response.status_code == 202
    preview_id = response.json()["id"]
    assert finished(client, preview_id) == {"id": preview_id, "status": "ready", "error": None}
    engine = app.state.engine
    request = engine.renderer.requests[-1]
    assert (request.length, request.output_size, request.draft) == (5.0, (540, 960), True)
    assert request.style == ClipStyle(IntroTemplate.HOOK_TEXT, intro_text="Look")
    assert request.numbering == PartNumbering(1, 3)
    # Only the few seconds needed were downloaded.
    assert [section for _, section in engine.downloader.sections] == [(0, 8)]
    video = client.get(f"/api/style/preview/{preview_id}/file")
    assert video.status_code == 200 and video.content == b"clip"


def test_the_outro_preview_shows_the_end_and_reuses_a_download(
    client: TestClient, app: FastAPI, source_id: str
) -> None:
    first = start_preview(client, source_id, "outro").json()["id"]
    finished(client, first)
    second = start_preview(client, source_id, "outro", outro_text="New words").json()["id"]
    assert finished(client, second)["status"] == "ready"
    engine = app.state.engine
    assert [section for _, section in engine.downloader.sections] == [(23, 33)]
    request = engine.renderer.requests[-1]
    assert (request.length, request.start_offset) == (4.0, 3.0)
    assert request.style == ClipStyle(outro=OutroTemplate.PART_TEASER, outro_text="New words")


def test_a_new_preview_cancels_the_running_one_and_keeps_the_last_video(
    client: TestClient, app: FastAPI, source_id: str
) -> None:
    good = start_preview(client, source_id).json()["id"]
    finished(client, good)
    renderer = hold_previews(app)
    slow = start_preview(client, source_id, intro_text="a").json()["id"]
    wait_for(lambda: len(renderer.requests) == 1)
    newest = start_preview(client, source_id, intro_text="b").json()["id"]
    assert finished(client, slow)["status"] == "cancelled"
    assert client.get(f"/api/style/preview/{good}/file").status_code == 200
    renderer.release = True
    assert finished(client, newest)["status"] == "ready"
    previews = app.state.runtime.previews.folder
    assert sorted(path.stem for path in previews.glob("*.mp4") if "section" not in path.name) == (
        sorted([good, newest])
    )
    assert list(previews.glob("*.part")) == []


def test_a_preview_can_be_cancelled(client: TestClient, app: FastAPI, source_id: str) -> None:
    renderer = hold_previews(app)
    preview_id = start_preview(client, source_id).json()["id"]
    wait_for(lambda: renderer.requests)
    assert client.delete("/api/style/preview").status_code == 204
    assert finished(client, preview_id)["status"] == "cancelled"
    assert client.get(f"/api/style/preview/{preview_id}/file").status_code == 404


def test_a_failed_preview_says_why(client: TestClient, app: FastAPI, source_id: str) -> None:
    app.state.engine.renderer.fail_on = {1}
    preview_id = start_preview(client, source_id).json()["id"]
    assert finished(client, preview_id) == {
        "id": preview_id,
        "status": "failed",
        "error": "ffmpeg_failed",
    }


def test_a_preview_waits_for_the_heavy_work_to_finish(
    client: TestClient, app: FastAPI, source_id: str
) -> None:
    previews = app.state.runtime.previews
    with previews._slot.hold(CancelToken()):
        preview_id = start_preview(client, source_id).json()["id"]
        time.sleep(0.2)
        assert previews.state(preview_id).status.value == "waiting"
        assert app.state.engine.renderer.requests == []
    assert finished(client, preview_id)["status"] == "ready"


def test_creating_clips_stops_the_preview(client: TestClient, app: FastAPI, source_id: str) -> None:
    renderer = hold_previews(app)
    preview_id = start_preview(client, source_id).json()["id"]
    wait_for(lambda: renderer.requests)
    assert client.post("/api/jobs").status_code == 201
    assert finished(client, preview_id)["status"] == "cancelled"
    wait_idle(app)


def test_a_preview_needs_a_template_and_known_ids(client: TestClient, source_id: str) -> None:
    nothing = start_preview(client, source_id, "intro", intro="none")
    assert (nothing.status_code, nothing.json()["error"]["code"]) == (422, "nothing_to_preview")
    for path in ("events", "file"):
        missing = client.get(f"/api/style/preview/nope/{path}")
        assert (missing.status_code, missing.json()["error"]["code"]) == (404, "preview_not_found")


def test_a_local_file_preview_reads_the_file_in_place(
    client: TestClient, app: FastAPI, tmp_path: Path
) -> None:
    movie = tmp_path / "movie.mp4"
    movie.write_bytes(b"video")
    source = client.post("/api/source/file", json={"path": str(movie)}).json()
    client.put(
        "/api/clip-settings",
        json={
            "source_id": source["id"],
            "split_mode": "auto",
            "length_seconds": 30,
            "clip_count": 2,
            "start_from": 0,
            "manual_clips": [],
            "output_mode": "follow_person",
            "crop_position": 50,
        },
    )
    preview_id = start_preview(client, source["id"], "outro").json()["id"]
    assert finished(client, preview_id)["status"] == "ready"
    engine = app.state.engine
    request = engine.renderer.requests[-1]
    assert request.input_path == movie and request.start_offset == 26.0
    assert request.crop_path is None  # no face search for a preview
    assert engine.finder.calls == [] and engine.downloader.sections == []
