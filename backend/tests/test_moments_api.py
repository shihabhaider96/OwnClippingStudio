"""The "Find moments" API and what the rest of the app does with found moments (fakes only)."""

import json
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.domain.clip_settings import ClipRange
from tests.job_fakes import FakeDisk
from tests.test_jobs_api import app, client, disk, prepare, wait_idle
from tests.test_style_api import finished

__all__ = ["app", "client", "disk"]  # fixtures shared with the jobs API tests

FIND = {"language": "auto", "quality": "fast", "allow_download": True}


def search(client: TestClient, app: FastAPI) -> dict[str, Any]:
    """Search the chosen video and wait for the result."""
    assert client.post("/api/moments/find", json=FIND).status_code == 202
    assert app.state.runtime.moments.wait_until_idle(15)
    body: dict[str, Any] = client.get("/api/moments").json()
    assert body["status"] == "done", body
    return body


@pytest.fixture
def source_id(client: TestClient) -> str:
    """A chosen one hour video."""
    return prepare(client)


@pytest.fixture
def found(client: TestClient, app: FastAPI, source_id: str) -> dict[str, Any]:
    """The result of a search of that video."""
    return search(client, app)


def use_moments(client: TestClient, source_id: str) -> Any:
    """Save the clip settings "Find moments"."""
    return client.put(
        "/api/clip-settings",
        json={
            "source_id": source_id,
            "split_mode": "moments",
            "length_seconds": 30,
            "clip_count": 2,
            "start_from": 0,
            "manual_clips": [],
            "output_mode": "fit_blur",
            "crop_position": 50,
        },
    )


def save_style(client: TestClient, source_id: str, **changes: Any) -> None:
    """Save a style with the "Hook text" intro."""
    body = {
        "source_id": source_id,
        "intro": "hook_text",
        "outro": "none",
        "intro_text": "",
        "outro_text": "",
        **changes,
    }
    assert client.put("/api/style", json=body).status_code == 200


def code(response: Any) -> str:
    """The error code of a refused request."""
    return str(response.json()["error"]["code"])


def test_moments_need_a_video(client: TestClient) -> None:
    refused = client.get("/api/moments")
    assert (refused.status_code, code(refused)) == (409, "no_source")


def test_an_unsearched_video_shows_what_a_search_costs(client: TestClient, source_id: str) -> None:
    body = client.get("/api/moments").json()
    assert body["status"] is None and body["moments"] == []
    assert [d["name"] for d in body["downloads"]] == ["speech", "language", "sound"]
    assert body["estimate_seconds"] > 600
    slower = client.get("/api/moments", params={"language": "ur", "quality": "better"}).json()
    assert slower["estimate_seconds"] > body["estimate_seconds"]


def test_downloads_need_consent(client: TestClient, source_id: str) -> None:
    refused = client.post("/api/moments/find", json={**FIND, "allow_download": False})
    assert (refused.status_code, code(refused)) == (409, "download_consent_needed")


def test_a_search_that_does_not_fit_on_the_disk_is_refused(
    client: TestClient, source_id: str, disk: FakeDisk
) -> None:
    disk.free = 1000
    refused = client.post("/api/moments/find", json=FIND)
    assert (refused.status_code, code(refused)) == (507, "not_enough_space")


def test_a_search_delivers_moments(client: TestClient, found: dict[str, Any]) -> None:
    assert found["spoken"] == "en" and found["downloads"] == []
    first = found["moments"][0]
    assert first["title"] and first["first_words"] and first["selected"]
    assert first["end_ms"] - first["start_ms"] >= 15_000
    events = client.get("/api/moments/events").text
    states = [json.loads(line[6:]) for line in events.splitlines() if line.startswith("data: ")]
    assert states[-1]["status"] == "done"
    sentences = client.get("/api/moments/sentences").json()["sentences"]
    assert sentences[first["first"]]["start_ms"] >= first["start_ms"]


def test_moments_are_picked_and_adjusted(client: TestClient, found: dict[str, Any]) -> None:
    first = found["moments"][0]
    none = client.post("/api/moments/select", json={"selected": False}).json()
    assert not any(m["selected"] for m in none["moments"])
    path = f"/api/moments/{first['id']}"
    long_hook = "This hook line is far too long to fit on one small phone screen"
    edited = client.patch(
        path, json={"selected": True, "last": first["last"] + 1, "hook": long_hook}
    ).json()
    changed = next(m for m in edited["moments"] if m["id"] == first["id"])
    assert changed["selected"] and changed["end_ms"] > first["end_ms"]
    assert len(changed["hook"]) <= 40 and long_hook.startswith(changed["hook"])
    assert edited["revision"] > found["revision"]
    assert code(client.patch(path, json={"first": 9, "last": 3})) == "bad_moment_range"
    assert code(client.patch(path, json={"first": 0, "last": 100_000})) == "bad_moment_range"
    missing = client.patch("/api/moments/nothing", json={"selected": True})
    assert (missing.status_code, code(missing)) == (404, "moment_not_found")


def test_picked_moments_become_the_clips(
    client: TestClient, source_id: str, found: dict[str, Any]
) -> None:
    saved = use_moments(client, source_id).json()
    picked = sorted((m for m in found["moments"] if m["selected"]), key=lambda m: m["start_ms"])
    assert [ClipRange(c["start"], c["end"]) for c in saved["moment_clips"]] == [
        ClipRange(m["start_ms"] / 1000, m["end_ms"] / 1000) for m in picked
    ]


def test_using_moments_needs_a_pick(
    client: TestClient, source_id: str, found: dict[str, Any]
) -> None:
    client.post("/api/moments/select", json={"selected": False})
    saved = use_moments(client, source_id)
    assert saved.status_code == 200 and saved.json()["moment_clips"] == []
    refused = client.post("/api/jobs")
    assert (refused.status_code, code(refused)) == (409, "no_settings")


def test_clips_of_moments_get_their_hook_and_cold_open(
    client: TestClient, app: FastAPI, source_id: str, found: dict[str, Any]
) -> None:
    use_moments(client, source_id)
    save_style(client, source_id, cold_open=True)
    started = client.post("/api/jobs")
    assert started.status_code == 201, started.json()
    wait_idle(app)
    requests = app.state.engine.renderer.requests
    picked = sorted((m for m in found["moments"] if m["selected"]), key=lambda m: m["start_ms"])
    assert [r.style.intro_text for r in requests] == [m["hook"] for m in picked]
    for request, moment in zip(requests, picked, strict=True):
        length = (moment["end_ms"] - moment["start_ms"]) / 1000
        assert (request.cold_open is not None) == moment["has_cold_open"]
        opening = request.cold_open.length if request.cold_open else 0.0
        assert request.length == pytest.approx(length + opening, abs=0.002)


def test_hooks_and_cold_open_can_be_off(
    client: TestClient, app: FastAPI, source_id: str, found: dict[str, Any]
) -> None:
    use_moments(client, source_id)
    save_style(client, source_id, ai_hook=False, intro_text="My own")
    assert client.post("/api/jobs").status_code == 201
    wait_idle(app)
    requests = app.state.engine.renderer.requests
    assert {r.style.intro_text for r in requests} == {"My own"}
    assert not any(r.cold_open for r in requests)


def test_the_intro_preview_shows_the_cold_open(
    client: TestClient, app: FastAPI, source_id: str, found: dict[str, Any]
) -> None:
    use_moments(client, source_id)
    body = {
        "part": "intro",
        "style": {
            "source_id": source_id,
            "intro": "hook_text",
            "outro": "none",
            "intro_text": "",
            "outro_text": "",
            "cold_open": True,
        },
    }
    started = client.post("/api/style/preview", json=body)
    assert started.status_code == 202
    assert finished(client, started.json()["id"])["status"] == "ready"
    [request] = app.state.engine.renderer.requests
    assert request.cold_open is not None and request.style.intro_text


def test_captions_of_moments_come_from_the_saved_transcript(
    client: TestClient, app: FastAPI, source_id: str, found: dict[str, Any]
) -> None:
    use_moments(client, source_id)
    body = client.get("/api/captions").json()
    assert body["status"] == "done" and body["exists"] and not body["outdated"]
    first = body["clips"][0]["lines"][0]
    assert 0 <= first["start_ms"] < 1000 and first["text"]
    changed = client.post(
        "/api/captions/clips/1/lines",
        json={"index": 0, "text": "fixed", "start_ms": first["start_ms"]},
    )
    assert changed.status_code == 200
    assert client.get("/api/captions").json()["clips"][0]["lines"][0]["text"] == "fixed"
    # Asked to write them again, they are cut from the transcript again at once.
    rewritten = client.post("/api/captions/generate").json()
    assert rewritten["status"] == "done"
    assert rewritten["clips"][0]["lines"][0]["text"] != "fixed"


def test_folders_stay_put_while_a_video_is_searched(
    client: TestClient, app: FastAPI, source_id: str
) -> None:
    app.state.runtime.moments.tools.listening.listener.block_on = 0
    assert client.post("/api/moments/find", json=FIND).status_code == 202
    assert app.state.runtime.moments.tools.listening.listener.blocked.wait(10)
    assert code(client.post("/api/temporary-files/clear", json={"include_kept": False})) == "busy"
    assert code(client.patch("/api/moments/x", json={"selected": True})) == "moments_running"
    stopped = client.post("/api/moments/cancel").json()
    assert stopped["status"] == "cancelled"
