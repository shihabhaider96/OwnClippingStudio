"""Captions through the API: writing them, editing, staleness, jobs and restarts (fakes only)."""

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.caption_service import CaptionService
from app.application.job_ports import StepFailedError
from app.config import Settings
from app.domain.caption_job import CaptionStatus
from app.domain.caption_settings import CaptionLanguage
from app.infrastructure.caption_repository import SqliteCaptionRepository
from app.main import create_app
from tests.job_fakes import FakeAudio, FakeTranscriber, make_engine, make_runtime
from tests.test_jobs_api import app, client, disk, prepare, wait_idle
from tests.test_style_api import NO_CAPTIONS, finished, style_body

__all__ = ["app", "client", "disk"]  # fixtures shared with the jobs API tests

CLASSIC = {**NO_CAPTIONS, "template": "classic"}


def captions_job(app: FastAPI) -> CaptionService:
    """The caption service of the app under test."""
    return app.state.runtime.captions  # type: ignore[no-any-return]


def transcriber(app: FastAPI) -> FakeTranscriber:
    """Its fake transcriber."""
    return captions_job(app)._transcriber  # type: ignore[return-value]


def cut(app: FastAPI) -> FakeAudio:
    """Its fake sound cutter."""
    return captions_job(app)._audio  # type: ignore[return-value]


def choose(client: TestClient, source_id: str, **captions: Any) -> None:
    """Save a style with these caption choices."""
    body = style_body(source_id, intro="none", outro="none", captions={**CLASSIC, **captions})
    assert client.put("/api/style", json=body).status_code == 200


def generate(client: TestClient, app: FastAPI) -> dict[str, Any]:
    """Start writing captions and wait until it is done."""
    assert client.post("/api/captions/generate").status_code == 202
    assert captions_job(app).wait_until_idle(10)
    return dict(client.get("/api/captions").json())


def edit(client: TestClient, number: int, index: int | None, text: str, start: int = 0) -> Any:
    """Change one caption line through the API."""
    body = {"index": index, "text": text, "start_ms": start}
    return client.post(f"/api/captions/clips/{number}/lines", json=body)


def texts(view: dict[str, Any], number: int) -> list[str]:
    """The line texts of one clip."""
    return [line["text"] for line in view["clips"][number - 1]["lines"]]


def test_nothing_is_there_before_captions_are_written(client: TestClient) -> None:
    view = client.get("/api/captions").json()
    assert (view["status"], view["exists"], view["clips"]) == ("idle", False, [])


def test_writing_downloads_only_the_sound_of_each_clip(client: TestClient, app: FastAPI) -> None:
    source_id = prepare(client)
    choose(client, source_id, language="ur")
    assert client.get("/api/captions").json()["ready_models"] == []
    view = generate(client, app)
    assert (view["status"], view["outdated"], view["ready_models"]) == ("done", False, ["fast"])
    assert transcriber(app).opened == [Path("model-fast")]  # loaded once for both clips
    assert transcriber(app).closed == 1
    assert [texts(view, 1), texts(view, 2)] == [["hello world"], ["hello world"]]
    engine = app.state.engine
    assert [section for _, section in engine.downloader.audio] == [(0, 33), (27, 63)]
    assert engine.downloader.sections == [] and engine.downloader.full == []
    assert transcriber(app).languages == [CaptionLanguage.URDU] * 2
    assert [call[1:] for call in cut(app).calls] == [(0.0, 30.0), (3.0, 30.0)]
    assert not captions_job(app).folder.exists()


def test_the_better_model_is_used_when_chosen(client: TestClient, app: FastAPI) -> None:
    choose(client, prepare(client), quality="better", language="ur")
    view = generate(client, app)
    assert (view["quality"], view["ready_models"]) == ("better", ["better"])
    assert transcriber(app).opened == [Path("model-better")]
    assert client.get("/api/style").json()["style"]["captions"]["quality"] == "better"


def test_a_local_file_is_read_in_place(client: TestClient, app: FastAPI, tmp_path: Path) -> None:
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"video")
    source = client.post("/api/source/file", json={"path": str(video)}).json()
    body = {
        "source_id": source["id"],
        "split_mode": "auto",
        "length_seconds": 15,
        "clip_count": 2,
        "start_from": 0,
        "manual_clips": [],
        "output_mode": "fit_blur",
        "crop_position": 50,
    }
    assert client.put("/api/clip-settings", json=body).status_code == 200
    assert generate(client, app)["status"] == "done"
    assert app.state.engine.downloader.audio == []
    assert [call[:2] for call in cut(app).calls] == [(video, 0.0), (video, 15.0)]


def test_a_silent_video_gets_empty_captions(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    app.state.engine.probe.has_audio = False
    view = generate(client, app)
    assert view["status"] == "done" and texts(view, 1) == []
    assert transcriber(app).languages == []


def test_the_progress_stream_ends_with_the_finished_captions(
    client: TestClient, app: FastAPI
) -> None:
    prepare(client)
    client.post("/api/captions/generate")
    text = client.get("/api/captions/events").text
    states = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]
    assert states[-1]["status"] == "done"


def test_a_failure_keeps_the_finished_clips_and_says_why(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    transcriber(app).fail_on = 2
    view = generate(client, app)
    assert (view["status"], view["error"]) == ("failed", "transcription_failed")
    assert texts(view, 1) == ["hello world"] and texts(view, 2) == []


def test_a_model_that_cannot_be_downloaded_fails_clearly(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    captions_job(app)._model.error = StepFailedError("no_internet", "offline")  # type: ignore[attr-defined]
    assert generate(client, app)["error"] == "no_internet"


def test_cancel_stops_the_writing_and_nothing_changes_meanwhile(
    client: TestClient, app: FastAPI
) -> None:
    source_id = prepare(client)
    choose(client, source_id)
    fake = transcriber(app)
    fake.block_on = 2
    client.post("/api/captions/generate")
    assert fake.blocked.wait(10)
    running = client.get("/api/captions").json()
    assert running["status"] == "running"
    assert running["progress"]["stage"] == "transcribing"
    assert (running["progress"]["clip_number"], running["progress"]["clip_count"]) == (2, 2)
    refused = edit(client, 1, 0, "x")
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "captions_running")
    assert client.post("/api/jobs").json()["error"]["code"] == "captions_running"
    cancelled = client.post("/api/captions/cancel").json()
    assert cancelled["status"] == "cancelled" and cancelled["progress"] is None
    assert captions_job(app).wait_until_idle(10)
    assert client.get("/api/captions").json()["status"] == "cancelled"
    assert texts(cancelled, 1) == ["hello world"]


def test_closing_the_app_leaves_the_job_to_resume(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")

    def build() -> tuple[FastAPI, FakeTranscriber]:
        """An app over the same database, as after a restart."""
        engine = make_engine(tmp_path / "data", settings.db_path)
        application = create_app(settings, make_runtime(engine))
        application.state.engine = engine
        return application, transcriber(application)

    from app.api import source as source_api
    from tests.test_jobs_api import Reader

    first, fake = build()
    first.dependency_overrides[source_api.get_metadata_reader] = lambda: Reader()
    fake.block_on = 2
    with TestClient(first) as client:
        prepare(client)
        client.post("/api/captions/generate")
        assert fake.blocked.wait(10)
    stored = SqliteCaptionRepository(settings.db_path).current()
    assert stored is not None and stored.status is CaptionStatus.RUNNING

    second, again = build()
    with TestClient(second) as client:
        assert captions_job(second).wait_until_idle(10)
        view = client.get("/api/captions").json()
    assert view["status"] == "done"
    assert [texts(view, 1), texts(view, 2)] == [["hello world"], ["hello world"]]
    assert len(again.languages) == 1  # only the clip without lines was written


def test_captions_are_outdated_when_the_clips_change(client: TestClient, app: FastAPI) -> None:
    source_id = prepare(client)
    generate(client, app)
    prepare_again = client.get("/api/clip-settings").json()["settings"]
    assert prepare_again["source_id"] == source_id
    client.put("/api/clip-settings", json={**prepare_again, "clip_count": 3})
    view = client.get("/api/captions").json()
    assert (view["exists"], view["outdated"], view["clips"]) == (True, True, [])
    assert edit(client, 1, 0, "x").json()["error"]["code"] == "captions_outdated"
    client.put("/api/clip-settings", json=prepare_again)
    assert client.get("/api/captions").json()["outdated"] is False


def test_the_same_link_chosen_again_keeps_its_captions(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    generate(client, app)
    prepare(client)
    assert client.get("/api/captions").json()["outdated"] is False
    client.post("/api/source/link", json={"url": "https://a.com/other"})
    assert client.get("/api/captions").json()["exists"] is False


def test_typed_captions_need_no_transcription(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    assert edit(client, 1, None, "too early").json()["error"]["code"] == "captions_outdated"
    view = client.post("/api/captions/own").json()
    assert (view["exists"], view["status"], texts(view, 1)) == (True, "idle", [])
    view = edit(client, 1, None, "typed by me", 5000).json()
    assert view["clips"][0]["lines"] == [{"start_ms": 5000, "end_ms": 7000, "text": "typed by me"}]
    assert client.post("/api/captions/own").json()["clips"] == view["clips"]
    assert edit(client, 9, None, "x").json()["error"]["code"] == "clip_not_found"
    assert edit(client, 1, 0, "").json()["clips"][0]["lines"] == []
    assert transcriber(app).languages == []


def test_edits_keep_the_timing_and_raise_the_revision(client: TestClient, app: FastAPI) -> None:
    prepare(client)
    before = generate(client, app)
    after = edit(client, 1, 0, "Hello World", 1000).json()
    assert after["clips"][0]["lines"] == [{"start_ms": 1000, "end_ms": 2000, "text": "Hello World"}]
    assert after["revision"] > before["revision"]


def test_the_job_burns_the_stored_captions_and_saves_the_subtitles(
    client: TestClient, app: FastAPI
) -> None:
    source_id = prepare(client)
    choose(client, source_id, save_subtitle_file=True)
    generate(client, app)
    edit(client, 2, 0, "edited words", 1000)
    # An intro card moves the subtitle times, because the saved clip starts later.
    body = style_body(
        source_id,
        intro="title_card",
        outro="none",
        captions={**CLASSIC, "save_subtitle_file": True},
    )
    client.put("/api/style", json=body)
    job_id = client.post("/api/jobs").json()["id"]
    wait_idle(app)
    requests = app.state.engine.renderer.requests
    assert [[line.text for line in r.captions] for r in requests] == [
        ["hello world"],
        ["edited words"],
    ]
    assert len(transcriber(app).languages) == 2  # the export transcribed nothing
    output = app.state.engine.folders.output
    files = sorted(output.glob("*.srt"))
    assert [path.with_suffix(".mp4").is_file() for path in files] == [True, True]
    assert "00:00:02,500 --> 00:00:03,500\nedited words" in files[1].read_text(encoding="utf-8")
    assert client.delete(f"/api/jobs/{job_id}/clips/2").status_code == 200
    assert sorted(output.glob("*.srt")) == files[:1]


def test_outdated_or_switched_off_captions_are_not_burned_in(
    client: TestClient, app: FastAPI
) -> None:
    source_id = prepare(client)
    generate(client, app)
    client.put("/api/style", json=style_body(source_id, intro="none", outro="none"))
    client.post("/api/jobs")
    wait_idle(app)
    choose(client, source_id, save_subtitle_file=True)
    settings = client.get("/api/clip-settings").json()["settings"]
    client.put("/api/clip-settings", json={**settings, "clip_count": 3})
    client.post("/api/jobs")
    wait_idle(app)
    assert all(request.captions == () for request in app.state.engine.renderer.requests)
    assert list(app.state.engine.folders.output.glob("*.srt")) == []


def test_the_caption_preview_shows_the_sample_until_there_are_lines(
    client: TestClient, app: FastAPI
) -> None:
    source_id = prepare(client)
    body = style_body(source_id, intro="none", outro="none", captions=CLASSIC)

    def preview() -> list[str]:
        """Ask for a caption preview and return the answer."""
        payload = {"part": "captions", "style": body, "sample_text": "Sample words"}
        started = client.post("/api/style/preview", json=payload)
        assert finished(client, started.json()["id"])["status"] == "ready"
        return [line.text for line in app.state.engine.renderer.requests[-1].captions]

    assert preview() == ["Sample words"]
    generate(client, app)
    assert preview() == ["hello world"]
    off = {"part": "captions", "style": {**body, "captions": NO_CAPTIONS}}
    assert client.post("/api/style/preview", json=off).json()["error"]["code"] == (
        "nothing_to_preview"
    )


def type_rude_caption(client: TestClient, source_id: str) -> None:
    """Typed captions with one offensive word, and a style that burns them in with a `.srt`."""
    choose(client, source_id, save_subtitle_file=True, source="own")
    client.post("/api/captions/own")
    assert edit(client, 1, None, "what the Fuck, really", 1000).status_code == 200


def burned_text(app: FastAPI) -> str:
    """The first caption line of the first rendered clip."""
    return str(app.state.engine.renderer.requests[0].captions[0].text)


def test_offensive_words_are_masked_when_burned_in_and_in_the_srt(
    client: TestClient, app: FastAPI
) -> None:
    source_id = prepare(client)
    type_rude_caption(client, source_id)
    client.post("/api/jobs")
    wait_idle(app)
    assert burned_text(app) == "what the F***, really"
    srt = sorted(app.state.engine.folders.output.glob("*.srt"))[0].read_text(encoding="utf-8")
    assert "what the F***, really" in srt and "Fuck" not in srt


def test_the_editor_keeps_the_real_words_and_lists_the_masked_ones(
    client: TestClient, app: FastAPI
) -> None:
    source_id = prepare(client)
    type_rude_caption(client, source_id)
    view = client.get("/api/captions").json()
    assert view["hide_bad_words"] is True
    assert view["clips"][0]["lines"][0]["text"] == "what the Fuck, really"
    assert view["clips"][0]["masked_words"] == [
        {"word": "fuck", "shown": "F***", "uncensored": False}
    ]
    assert view["clips"][1]["masked_words"] == []


def test_a_word_can_be_shown_on_purpose_and_masked_again(client: TestClient, app: FastAPI) -> None:
    source_id = prepare(client)
    type_rude_caption(client, source_id)
    shown = client.post(
        "/api/captions/clips/1/uncensor", json={"word": "Fuck", "show": True}
    ).json()
    assert shown["clips"][0]["masked_words"][0]["uncensored"] is True
    assert shown["revision"] > 0
    # Editing the line keeps the choice.
    edited = edit(client, 1, 0, "what the Fuck, really now", 1000).json()
    assert edited["clips"][0]["masked_words"][0]["uncensored"] is True
    client.post("/api/jobs")
    wait_idle(app)
    assert burned_text(app) == "what the Fuck, really now"
    hidden = client.post(
        "/api/captions/clips/1/uncensor", json={"word": "fuck", "show": False}
    ).json()
    assert hidden["clips"][0]["masked_words"][0]["uncensored"] is False


def test_the_switch_turns_masking_off_for_everything(client: TestClient, app: FastAPI) -> None:
    source_id = prepare(client)
    type_rude_caption(client, source_id)
    client.put("/api/app-settings", json={"hide_bad_words": False})
    view = client.get("/api/captions").json()
    assert view["hide_bad_words"] is False
    assert view["clips"][0]["masked_words"][0]["uncensored"] is True
    client.post("/api/jobs")
    wait_idle(app)
    assert burned_text(app) == "what the Fuck, really"
    srt = sorted(app.state.engine.folders.output.glob("*.srt"))[0].read_text(encoding="utf-8")
    assert "what the Fuck, really" in srt


def test_uncensoring_needs_existing_captions_and_clips(client: TestClient) -> None:
    source_id = prepare(client)
    body = {"word": "fuck", "show": True}
    outdated = client.post("/api/captions/clips/1/uncensor", json=body)
    assert (outdated.status_code, outdated.json()["error"]["code"]) == (409, "captions_outdated")
    choose(client, source_id, source="own")
    client.post("/api/captions/own")
    missing = client.post("/api/captions/clips/9/uncensor", json=body)
    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "clip_not_found")


def test_the_preview_masks_offensive_words_too(client: TestClient, app: FastAPI) -> None:
    source_id = prepare(client)
    type_rude_caption(client, source_id)
    body = style_body(source_id, intro="none", outro="none", captions={**CLASSIC, "source": "own"})
    started = client.post("/api/style/preview", json={"part": "captions", "style": body})
    assert finished(client, started.json()["id"])["status"] == "ready"
    assert [line.text for line in app.state.engine.renderer.requests[-1].captions] == [
        "what the F***, really"
    ]
