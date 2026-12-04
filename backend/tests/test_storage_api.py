"""Tests for the folder and graphics card routes, and old clips after the clips folder changed."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import source as source_api
from app.api import storage as storage_api
from app.config import Settings
from app.domain.graphics import GpuInfo, GpuPart, GpuReason
from app.main import create_app
from tests.job_fakes import FakeGraphicsProbe, make_engine, make_runtime
from tests.test_jobs_api import Probe, Reader, prepare, wait_idle

CARD = GpuInfo("Quadro P1000", "582.67", 4096, 3400)


class Picker:
    """A folder dialog the test answers."""

    def __init__(self) -> None:
        """Nothing is picked until a test sets a folder."""
        self.answer: str | None = None
        self.asked: list[tuple[str, Path]] = []

    def pick(self, title: str, start: Path) -> str | None:
        """Remember the dialog and answer."""
        self.asked.append((title, start))
        return self.answer


@pytest.fixture
def picker() -> Picker:
    """The pretend dialog."""
    return Picker()


@pytest.fixture
def app(tmp_path: Path, picker: Picker) -> FastAPI:
    """An app over temporary folders with a pretend graphics card."""
    settings = Settings(data_dir=tmp_path / "data")
    engine = make_engine(tmp_path / "data", settings.db_path)
    probe = FakeGraphicsProbe(
        CARD, GpuPart(GpuReason.DRIVER_TOO_OLD), GpuPart(compute_type="int8_float32")
    )
    application = create_app(settings, make_runtime(engine, graphics=probe))
    application.dependency_overrides[source_api.get_metadata_reader] = lambda: Reader()
    application.dependency_overrides[source_api.get_media_probe] = lambda: Probe()
    application.dependency_overrides[storage_api.get_folder_picker] = lambda: picker
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A running app."""
    with TestClient(app) as running:
        yield running


def test_the_folders_are_shown_with_their_free_space(client: TestClient, app: FastAPI) -> None:
    body = client.get("/api/folders").json()
    folders = app.state.runtime.folders
    assert body["clips"] == {
        "path": str(folders.output),
        "free_bytes": 10**15,
        "note": None,
        "wanted": None,
    }
    assert body["work"]["path"] == str(folders.work)
    assert body["move"]["status"] == "idle"


def test_picking_a_folder_changes_nothing(client: TestClient, app: FastAPI, picker: Picker) -> None:
    assert client.post("/api/folders/pick", json={"kind": "work"}).json() == {"path": None}
    picker.answer = "D:/somewhere"
    assert client.post("/api/folders/pick", json={"kind": "clips"}).json() == {
        "path": "D:/somewhere"
    }
    folders = app.state.runtime.folders
    assert [start for _, start in picker.asked] == [folders.work, folders.output]
    assert client.post("/api/folders/pick", json={"kind": "other"}).status_code == 422


def test_old_clips_still_play_after_the_clips_folder_changed(
    client: TestClient, app: FastAPI, tmp_path: Path
) -> None:
    prepare(client)
    job_id = client.post("/api/jobs").json()["id"]
    wait_idle(app)
    old = app.state.runtime.folders.output
    changed = client.put("/api/folders/clips", json={"path": str(tmp_path / "new clips")})
    assert changed.json()["clips"]["path"] == str(tmp_path / "new clips")
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["output_dir"] == str(old)
    assert client.get(f"/api/jobs/{job_id}/clips/1/file").status_code == 200
    assert client.post(f"/api/jobs/{job_id}/open-folder?position=1").status_code == 204
    assert app.state.runtime.opener.opened[-1][0] == old
    clip = Path(job["clips"][0]["output_path"])
    assert clip.is_file()
    assert client.delete(f"/api/jobs/{job_id}/clips/1").status_code == 200
    assert not clip.exists()


def test_the_work_folder_moves_and_reports_it(
    client: TestClient, app: FastAPI, tmp_path: Path
) -> None:
    model = app.state.runtime.folders.models / "model.bin"
    model.parent.mkdir(parents=True, exist_ok=True)
    model.write_bytes(b"1234")
    target = tmp_path / "work"
    started = client.post("/api/folders/work", json={"path": str(target)})
    assert started.status_code == 200
    with client.stream("GET", "/api/folders/events") as stream:
        events = [json.loads(line[6:]) for line in stream.iter_lines() if line.startswith("data:")]
    assert events[-1]["status"] == "done" and events[-1]["percent"] == 100
    assert (target / "models" / "model.bin").read_bytes() == b"1234"
    assert client.get("/api/folders").json()["work"]["path"] == str(target)


def test_folder_problems_get_stable_codes(client: TestClient, app: FastAPI) -> None:
    work = app.state.runtime.folders.work
    for path, code in (("relative", "bad_folder"), (str(work / "cache"), "folders_overlap")):
        refused = client.put("/api/folders/clips", json={"path": path})
        assert refused.status_code == 400
        assert refused.json()["error"]["code"] == code
    app.state.runtime.worker.stop()
    prepare(client)
    assert client.post("/api/jobs").status_code == 201
    busy = client.post("/api/folders/work", json={"path": str(work.parent / "w")})
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "busy"


def test_the_graphics_card_and_its_switch(client: TestClient, app: FastAPI) -> None:
    app.state.runtime.graphics.wait()
    body = client.get("/api/graphics").json()
    assert body["enabled"] is True
    assert body["gpu"] == {
        "name": "Quadro P1000",
        "driver": "582.67",
        "total_bytes": 4096,
        "free_bytes": 3400,
    }
    assert body["export"] == {"available": False, "reason": "driver_too_old"}
    assert body["captions"] == {"available": True, "reason": None}
    assert client.put("/api/graphics", json={"enabled": False}).json()["enabled"] is False
    assert client.get("/api/graphics").json()["enabled"] is False
