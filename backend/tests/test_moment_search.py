"""The search job: listening in pieces, asking the model, resuming, stopping and failing."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from app.application.heavy_work import HeavySlot
from app.application.job_ports import StepFailedError
from app.application.moment_listening import piece_cuts, video_folder
from app.application.moment_service import rate_name, transcript_key
from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.captions import video_key
from app.domain.moment_job import MomentSession, MomentStatus, Transcript
from app.domain.source import Source, SourceError, SourceErrorCode, SourceKind
from app.infrastructure import database
from tests.job_fakes import Engine, link_source, make_engine
from tests.moment_fakes import Search, default_answer, make_search

# Long enough for two pieces of about ten minutes.
_DURATION = 1200.0


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    """Fakes around a real database."""
    db_path = tmp_path / "jobs.db"
    connection = database.connect(db_path)
    database.migrate(connection)
    connection.close()
    return make_engine(tmp_path, db_path)


@pytest.fixture
def search(engine: Engine) -> Iterator[Search]:
    """A search around fakes; stopped afterwards."""
    made = make_search(engine, HeavySlot())
    yield made
    made.service.stop()


def run(search: Search, source: Source | None = None, **changes: object) -> MomentSession:
    """Search a video and return the finished session."""
    session = MomentSession(source=source or link_source(_DURATION))
    search.service.start(replace(session, **changes))  # type: ignore[arg-type]
    assert search.service.wait_until_idle(15)
    stored = search.service.tools.repository.current()
    assert stored is not None
    return stored


def saved_transcript(search: Search, session: MomentSession) -> Transcript:
    """The transcript of a session."""
    found = search.service.tools.transcripts.get(transcript_key(session))
    assert found is not None
    return found


def test_a_search_listens_asks_and_ranks(search: Search, engine: Engine) -> None:
    def answer(system: str, user: str) -> str:
        # Speech to text must be gone before the model answers.
        assert search.listener.closed == 1
        return default_answer(system, user)

    search.model.answer = answer
    done = run(search)
    assert done.status is MomentStatus.DONE
    assert done.moments
    assert [m.score for m in done.moments] == sorted((m.score for m in done.moments), reverse=True)
    assert all(15_000 <= m.length_ms <= 90_000 for m in done.moments)
    assert any(m.selected for m in done.moments)
    assert any(m.cold_open for m in done.moments)
    assert engine.downloader.sound == ["https://www.youtube.com/watch?v=abc123"]
    assert search.listener.transcribed == ["en", "en"]
    assert search.listener.detections == 5
    assert (search.model.opened, search.model.closed) == (1, 1)
    transcript = saved_transcript(search, done)
    assert transcript.is_complete and transcript.spoken == "en"
    assert transcript.words[len(search.listener.words)].start_ms >= 585_000
    assert not video_folder(engine.folders, video_key(done.source)).exists()
    assert search.service.progress() is None


def test_a_video_is_never_transcribed_twice(search: Search, engine: Engine) -> None:
    run(search)
    again = run(search)
    assert again.status is MomentStatus.DONE
    assert len(search.listener.transcribed) == 2
    assert len(engine.downloader.sound) == 1


def test_a_chosen_language_is_not_guessed(search: Search) -> None:
    run(search, language=CaptionLanguage.URDU, quality=CaptionQuality.BETTER)
    assert search.listener.detections == 0
    assert search.listener.transcribed == ["ur", "ur"]


def test_a_local_file_is_read_in_place(search: Search, engine: Engine, tmp_path: Path) -> None:
    film = tmp_path / "film.mp4"
    film.write_bytes(b"video")
    source = Source("f1", SourceKind.FILE, "Film", 300.0, file_path=str(film))
    done = run(search, source)
    assert done.status is MomentStatus.DONE
    assert engine.downloader.sound == []
    assert search.audio.calls[0][0] == film
    assert film.exists()


def test_an_unusable_answer_is_asked_again(search: Search) -> None:
    bad = {"left": 1}

    def answer(system: str, user: str) -> str:
        if bad["left"]:
            bad["left"] -= 1
            return "Sure! Here are the moments:"
        return default_answer(system, user)

    search.model.answer = answer
    done = run(search)
    assert done.status is MomentStatus.DONE and done.moments
    assert [again for _, _, again in search.model.asked[:3]] == [False, True, False]


def test_answers_that_stay_unusable_are_skipped(search: Search) -> None:
    search.model.answer = lambda system, user: '{"moments": 7}'
    done = run(search)
    assert done.status is MomentStatus.DONE
    assert done.moments == ()


def test_an_unusable_second_look_keeps_the_first_judgement(search: Search) -> None:
    search.model.answer = lambda system, user: (
        "no" if "CLIP START" in user else default_answer(system, user)
    )
    assert run(search).moments


def test_closing_the_app_leaves_a_search_that_continues(engine: Engine) -> None:
    first = make_search(engine, HeavySlot())
    first.listener.block_on = 1
    first.service.start(MomentSession(source=link_source(_DURATION)))
    assert first.listener.blocked.wait(10)
    first.service.stop()
    stored = first.service.tools.repository.current()
    assert stored is not None and stored.status.is_active
    assert saved_transcript(first, stored).pieces_done == 1

    second = make_search(engine, HeavySlot())
    second.service.resume()
    assert second.service.wait_until_idle(15)
    done = second.service.tools.repository.current()
    assert done is not None and done.status is MomentStatus.DONE
    assert second.listener.transcribed == ["en"]
    assert len(engine.downloader.sound) == 1


def test_stop_cancels_and_keeps_what_was_heard(search: Search) -> None:
    search.listener.block_on = 1
    search.service.start(MomentSession(source=link_source(_DURATION)))
    assert search.listener.blocked.wait(10)
    assert search.service.is_searching
    search.service.cancel()
    assert search.service.wait_until_idle(10)
    stored = search.service.tools.repository.current()
    assert stored is not None and stored.status is MomentStatus.CANCELLED
    assert saved_transcript(search, stored).pieces_done == 1
    search.service.resume()
    assert search.service.wait_until_idle(5)
    assert not search.service.is_searching


@pytest.mark.parametrize("code", ["model_failed", "no_internet"])
def test_a_failed_step_is_recorded(search: Search, code: str) -> None:
    search.model.error = StepFailedError(code)
    failed = run(search)
    assert (failed.status, failed.error) == (MomentStatus.FAILED, code)


def test_a_video_without_words_says_so(search: Search) -> None:
    search.listener.words = []
    assert run(search).error == "no_speech"


def test_a_video_without_sound_says_so(search: Search, engine: Engine) -> None:
    engine.probe.has_audio = False
    assert run(search).error == "no_speech"


def test_replays_are_used_and_a_missing_one_is_fine(search: Search) -> None:
    search.replays.metadata = {"heatmap": [{"start_time": 100, "end_time": 200, "value": 0.9}]}
    assert run(search).work.replays
    search.replays.error = SourceError(SourceErrorCode.NO_INTERNET, "offline")
    done = run(search)
    assert done.status is MomentStatus.DONE and done.work.replays == ()


def test_the_speed_of_a_search_is_remembered(
    search: Search, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = iter(range(0, 100_000, 100))
    monkeypatch.setattr("app.application.moment_service.time.monotonic", lambda: next(clock))
    done = run(search)
    rates = search.service.tools.rates.rates(rate_name(done.quality, done.language.value, False))
    assert rates is not None
    assert rates.speech == pytest.approx(300) and rates.model == pytest.approx(300)


def test_pieces_are_cut_where_it_is_quiet_and_no_crumb_is_left() -> None:
    levels = [-20.0] * 20_000
    levels[5950] = -60.0
    assert piece_cuts(levels, 1500.0)[0] == 595.0
    assert piece_cuts(levels, 640.0) == (640.0,)
    assert piece_cuts(levels, 1500.0)[-1] == 1500.0
