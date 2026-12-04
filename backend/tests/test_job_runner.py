"""Tests for the job runner with fake yt-dlp, FFmpeg and face finder (real SQLite)."""

import errno
from pathlib import Path

import pytest

from app.application.job_ports import CancelToken, StepFailedError
from app.application.job_runner import cleanup_leftovers, find_cached
from app.application.job_use_cases import ResumeJobs
from app.application.job_worker import JobWorker
from app.domain.clip_settings import OutputMode
from app.domain.download_plan import DownloadMode
from app.domain.job import ClipStatus, JobStatus, JobStep
from app.infrastructure import database
from app.infrastructure.job_repository import SqliteJobRepository
from tests.job_fakes import Engine, file_source, link_source, make_engine, make_job


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """A migrated database file."""
    path = tmp_path / "jobs.db"
    connection = database.connect(path)
    database.migrate(connection)
    connection.close()
    return path


@pytest.fixture
def engine(tmp_path: Path, db_path: Path) -> Engine:
    """A runner with fakes."""
    return make_engine(tmp_path, db_path)


def run(
    engine: Engine, db_path: Path, job_id: str = "job1", token: CancelToken | None = None
) -> None:
    """Run a stored job to its end."""
    engine.runner.run(job_id, token or CancelToken())
    assert SqliteJobRepository(db_path).get(job_id) is not None


def store(db_path: Path, job: object) -> SqliteJobRepository:
    """Save a job in the database."""
    repo = SqliteJobRepository(db_path)
    repo.create(job)  # type: ignore[arg-type]
    return repo


def test_section_job_downloads_only_the_padded_ranges_and_cleans_up(
    engine: Engine, db_path: Path
) -> None:
    repo = store(db_path, make_job(link_source(), [(100, 130), (500, 530)]))
    run(engine, db_path)
    job = repo.get("job1")
    assert job is not None
    assert job.status is JobStatus.DONE
    assert [clip.status for clip in job.clips] == [ClipStatus.DONE, ClipStatus.DONE]
    assert [section for _, section in engine.downloader.sections] == [(97, 133), (497, 533)]
    assert engine.downloader.full == []
    # The clip starts 3 seconds into the padded download.
    assert [request.start_offset for request in engine.renderer.requests] == [3.0, 3.0]
    assert [request.length for request in engine.renderer.requests] == [30.0, 30.0]
    names = sorted(path.name for path in engine.folders.output.iterdir())
    assert names == ["My Talk_clip1.mp4", "My Talk_clip2.mp4"]
    assert list(engine.folders.temp.iterdir()) == []  # temp downloads are deleted
    assert all(clip.output_path for clip in job.clips)


def test_a_clip_at_the_start_has_less_padding_before_it(engine: Engine, db_path: Path) -> None:
    store(db_path, make_job(link_source(), [(1, 31)]))
    run(engine, db_path)
    assert engine.downloader.sections[0][1] == (0, 34)
    assert engine.renderer.requests[0].start_offset == 1.0


def test_local_file_is_read_in_place_without_any_download(
    engine: Engine, db_path: Path, tmp_path: Path
) -> None:
    video = tmp_path / "holiday.mp4"
    video.write_bytes(b"v")
    store(db_path, make_job(file_source(video), [(10, 40)], DownloadMode.LOCAL_FILE))
    run(engine, db_path)
    assert engine.downloader.sections == [] and engine.downloader.full == []
    request = engine.renderer.requests[0]
    assert request.input_path == video
    assert request.start_offset == 10.0
    assert video.exists()  # the person's own file is never deleted
    assert (engine.folders.output / "holiday_clip1.mp4").is_file()


def test_full_download_happens_once_and_is_deleted_afterwards(
    engine: Engine, db_path: Path
) -> None:
    store(db_path, make_job(link_source(), [(100, 130), (500, 530)], DownloadMode.FULL))
    run(engine, db_path)
    assert len(engine.downloader.full) == 1
    assert engine.downloader.sections == []
    assert [request.start_offset for request in engine.renderer.requests] == [100.0, 500.0]
    assert list(engine.folders.temp.iterdir()) == []
    assert find_cached(engine.folders.cache, "youtube_abc123") is None


def test_keep_downloads_leaves_the_full_download_in_the_cache(
    engine: Engine, db_path: Path
) -> None:
    store(db_path, make_job(link_source(), [(100, 130)], DownloadMode.FULL, keep=True))
    run(engine, db_path)
    kept = find_cached(engine.folders.cache, "youtube_abc123")
    assert kept is not None and kept.is_file()


def test_a_cached_download_is_reused_without_downloading(engine: Engine, db_path: Path) -> None:
    engine.folders.cache.mkdir(parents=True)
    (engine.folders.cache / "youtube_abc123.mp4").write_bytes(b"old")
    store(db_path, make_job(link_source(), [(100, 130)], DownloadMode.CACHED))
    run(engine, db_path)
    assert engine.downloader.full == [] and engine.downloader.sections == []
    assert engine.renderer.requests[0].start_offset == 100.0
    assert (engine.folders.cache / "youtube_abc123.mp4").exists()


def test_a_download_that_ends_too_early_fails_the_clip(engine: Engine, db_path: Path) -> None:
    engine.probe.duration = 12.0  # a lost connection left only the beginning
    store(db_path, make_job(link_source(), [(100, 130)]))
    run(engine, db_path)
    job = SqliteJobRepository(db_path).get("job1")
    assert job is not None and job.clips[0].error == "video_too_short"
    assert engine.renderer.requests == []


def test_a_download_cut_before_its_first_picture_counts_as_cut_off(
    engine: Engine, db_path: Path
) -> None:
    engine.probe.duration, engine.probe.has_video = 0.0, False  # what a stalled connection left
    store(db_path, make_job(link_source(), [(100, 130)]))
    run(engine, db_path)
    job = SqliteJobRepository(db_path).get("job1")
    assert job is not None and job.clips[0].error == "video_too_short"


def test_a_full_drive_is_named_as_the_reason(engine: Engine, db_path: Path) -> None:
    engine.renderer.error = OSError(errno.ENOSPC, "No space left on device")
    store(db_path, make_job(link_source(), [(100, 130)]))
    run(engine, db_path)
    job = SqliteJobRepository(db_path).get("job1")
    assert job is not None and job.clips[0].error == "disk_full"


def test_a_cache_that_vanished_falls_back_to_a_full_download(engine: Engine, db_path: Path) -> None:
    store(db_path, make_job(link_source(), [(100, 130)], DownloadMode.CACHED))
    run(engine, db_path)
    assert len(engine.downloader.full) == 1


def test_follow_the_person_plans_a_path_and_adds_the_position(
    engine: Engine, db_path: Path
) -> None:
    store(db_path, make_job(link_source(), [(100, 130)], output_mode=OutputMode.FOLLOW_PERSON))
    run(engine, db_path)
    request = engine.renderer.requests[0]
    assert request.crop_path is not None
    assert engine.finder.calls[0][1:] == (3.0, 30.0, (1920, 1080))
    assert request.position_offset == 0.0
    steps = {event.step for event in engine.events.events}
    assert JobStep.FINDING_SPEAKER in steps


def test_no_face_at_all_means_a_center_crop(engine: Engine, db_path: Path) -> None:
    engine.finder.centers = [None, None, None]
    store(db_path, make_job(link_source(), [(100, 130)], output_mode=OutputMode.FOLLOW_PERSON))
    run(engine, db_path)
    assert engine.renderer.requests[0].crop_path is None


def test_other_modes_do_not_look_for_a_speaker(engine: Engine, db_path: Path) -> None:
    store(db_path, make_job(link_source(), [(100, 130)], output_mode=OutputMode.CENTER_CROP))
    run(engine, db_path)
    assert engine.finder.calls == []


def test_a_failed_clip_does_not_stop_the_others(engine: Engine, db_path: Path) -> None:
    engine.renderer.fail_on = {1}
    repo = store(db_path, make_job(link_source(), [(100, 130), (500, 530)]))
    run(engine, db_path)
    job = repo.get("job1")
    assert job is not None
    assert job.status is JobStatus.DONE
    assert [clip.status for clip in job.clips] == [ClipStatus.FAILED, ClipStatus.DONE]
    assert job.clips[0].error == "ffmpeg_failed"
    assert list(engine.folders.output.glob("*.part")) == []  # no half clip is left behind


def test_a_download_failure_is_recorded_with_its_code(engine: Engine, db_path: Path) -> None:
    engine.downloader.fail_section_starting = 497
    repo = store(db_path, make_job(link_source(), [(100, 130), (500, 530)]))
    run(engine, db_path)
    job = repo.get("job1")
    assert job is not None
    assert [clip.status for clip in job.clips] == [ClipStatus.DONE, ClipStatus.FAILED]
    assert job.clips[1].error == "unavailable"


def test_a_job_whose_clips_all_fail_is_failed(engine: Engine, db_path: Path) -> None:
    engine.downloader.error = StepFailedError("no_internet", "offline")
    repo = store(db_path, make_job(link_source(), [(100, 130)]))
    run(engine, db_path)
    job = repo.get("job1")
    assert job is not None and job.status is JobStatus.FAILED
    assert job.error == "all_clips_failed"


def test_a_failed_full_download_fails_every_clip_with_its_code(
    engine: Engine, db_path: Path
) -> None:
    engine.downloader.error = StepFailedError("no_internet", "offline")
    repo = store(db_path, make_job(link_source(), [(100, 130), (500, 530)], DownloadMode.FULL))
    run(engine, db_path)
    job = repo.get("job1")
    assert job is not None and job.status is JobStatus.FAILED
    assert job.error == "no_internet"
    assert [clip.error for clip in job.clips] == ["no_internet", "no_internet"]


def test_cancel_stops_cleans_up_and_keeps_finished_clips(engine: Engine, db_path: Path) -> None:
    engine.renderer.cancel_on = 2
    repo = store(db_path, make_job(link_source(), [(100, 130), (500, 530), (900, 930)]))
    run(engine, db_path)
    job = repo.get("job1")
    assert job is not None
    assert job.status is JobStatus.CANCELLED
    assert [clip.status for clip in job.clips] == [
        ClipStatus.DONE,
        ClipStatus.CANCELLED,
        ClipStatus.CANCELLED,
    ]
    assert [path.name for path in engine.folders.output.iterdir()] == ["My Talk_clip1.mp4"]
    assert list(engine.folders.temp.iterdir()) == []
    assert len(engine.downloader.sections) == 2  # the third clip was never downloaded


def test_cancel_before_start_runs_nothing(engine: Engine, db_path: Path) -> None:
    token = CancelToken()
    token.cancel()
    repo = store(db_path, make_job(link_source(), [(100, 130)]))
    run(engine, db_path, token=token)
    job = repo.get("job1")
    assert job is not None and job.status is JobStatus.CANCELLED
    assert engine.downloader.sections == []


def test_an_existing_clip_file_is_not_overwritten(engine: Engine, db_path: Path) -> None:
    engine.folders.output.mkdir(parents=True)
    (engine.folders.output / "My Talk_clip1.mp4").write_bytes(b"first run")
    store(db_path, make_job(link_source(), [(100, 130)]))
    run(engine, db_path)
    assert (engine.folders.output / "My Talk_clip1.mp4").read_bytes() == b"first run"
    assert (engine.folders.output / "My Talk_clip1 (2).mp4").read_bytes() == b"clip"


def test_a_title_with_forbidden_characters_gets_a_safe_name(engine: Engine, db_path: Path) -> None:
    store(db_path, make_job(link_source(title='A/B: "C"?'), [(100, 130)]))
    run(engine, db_path)
    assert [p.name for p in engine.folders.output.iterdir()] == ["A_B_ _C___clip1.mp4"]


def test_finished_jobs_are_not_run_again(engine: Engine, db_path: Path) -> None:
    store(db_path, make_job(link_source(), [(100, 130)]))
    run(engine, db_path)
    run(engine, db_path)
    assert len(engine.renderer.requests) == 1


def test_progress_is_throttled_but_every_state_change_is_sent(
    engine: Engine, db_path: Path
) -> None:
    engine.renderer.ticks = 200  # a burst of 200 ticks within a few milliseconds
    store(db_path, make_job(link_source(), [(100, 130)]))
    run(engine, db_path)
    events = engine.events.events
    assert len(events) < 20
    assert events[-1].status is JobStatus.DONE and events[-1].percent == 100
    assert {JobStep.DOWNLOADING, JobStep.CREATING} <= {event.step for event in events}
    percents = [event.percent for event in events]
    assert percents == sorted(percents)  # never goes backwards


def test_events_say_which_clip_of_how_many(engine: Engine, db_path: Path) -> None:
    store(db_path, make_job(link_source(), [(100, 130), (500, 530)]))
    run(engine, db_path)
    creating = [e for e in engine.events.events if e.step is JobStep.CREATING]
    assert {(e.clip_index, e.clip_count) for e in creating} == {(1, 2), (2, 2)}


def test_resume_skips_finished_clips_and_deletes_half_written_files(
    engine: Engine, db_path: Path
) -> None:
    job = make_job(link_source(), [(100, 130), (500, 530)])
    job.clips[0].status = ClipStatus.DONE
    job.clips[0].output_path = str(engine.folders.output / "My Talk_clip1.mp4")
    job.clips[1].status = ClipStatus.RUNNING
    job.status = JobStatus.RUNNING
    repo = store(db_path, job)
    engine.folders.output.mkdir(parents=True)
    (engine.folders.output / "My Talk_clip1.mp4").write_bytes(b"finished before the crash")
    (engine.folders.output / "My Talk_clip2.mp4.part").write_bytes(b"half")
    engine.folders.temp.mkdir(parents=True)
    (engine.folders.temp / "job1_clip2.mp4").write_bytes(b"half download")
    engine.folders.cache.mkdir(parents=True)
    (engine.folders.cache / "youtube_x.mp4.part").write_bytes(b"half")
    (engine.folders.cache / "youtube_kept.mp4").write_bytes(b"kept")

    worker = JobWorker(engine.runner)
    assert ResumeJobs(repo, worker, engine.folders).execute() == 1
    worker.start()
    assert worker.wait_until_idle(10)
    worker.stop()

    resumed = repo.get("job1")
    assert resumed is not None and resumed.status is JobStatus.DONE
    assert len(engine.renderer.requests) == 1  # only clip 2 was made again
    assert engine.renderer.requests[0].start_offset == 3.0
    assert (
        engine.folders.output / "My Talk_clip1.mp4"
    ).read_bytes() == b"finished before the crash"
    assert (engine.folders.output / "My Talk_clip2.mp4").read_bytes() == b"clip"
    assert list(engine.folders.output.glob("*.part")) == []
    assert list(engine.folders.temp.iterdir()) == []
    assert [p.name for p in engine.folders.cache.iterdir()] == ["youtube_kept.mp4"]


def test_resume_ignores_finished_and_cancelled_jobs(engine: Engine, db_path: Path) -> None:
    job = make_job(link_source(), [(100, 130)])
    job.status = JobStatus.CANCELLED
    repo = store(db_path, job)
    assert ResumeJobs(repo, JobWorker(engine.runner), engine.folders).execute() == 0


def test_stopping_the_worker_mid_job_interrupts_it_and_it_resumes(
    engine: Engine, db_path: Path
) -> None:
    repo = store(db_path, make_job(link_source(), [(100, 130), (500, 530), (900, 930)]))
    engine.renderer.block_on = 2
    worker = JobWorker(engine.runner)
    worker.start()
    worker.enqueue("job1")
    assert engine.renderer.blocked.wait(10)

    worker.stop()  # the app closes while clip 2 is being made

    stopped = repo.get("job1")
    assert stopped is not None and stopped.status is JobStatus.QUEUED
    assert [clip.status for clip in stopped.clips] == [
        ClipStatus.DONE,
        ClipStatus.QUEUED,
        ClipStatus.QUEUED,
    ]
    assert [path.name for path in engine.folders.output.iterdir()] == ["My Talk_clip1.mp4"]
    assert list(engine.folders.temp.iterdir()) == []
    assert JobStatus.CANCELLED not in {event.status for event in engine.events.events}

    engine.renderer.block_on = None
    restarted = JobWorker(engine.runner)
    assert ResumeJobs(repo, restarted, engine.folders).execute() == 1
    restarted.start()
    assert restarted.wait_until_idle(10)
    restarted.stop()

    resumed = repo.get("job1")
    assert resumed is not None and resumed.status is JobStatus.DONE
    assert all(clip.status is ClipStatus.DONE for clip in resumed.clips)
    # Clip 1 once, clip 2 interrupted and made again, clip 3 once.
    assert len(engine.renderer.requests) == 4
    assert sorted(path.name for path in engine.folders.output.iterdir()) == [
        "My Talk_clip1.mp4",
        "My Talk_clip2.mp4",
        "My Talk_clip3.mp4",
    ]


def test_stopping_the_worker_does_not_start_the_waiting_jobs(engine: Engine, db_path: Path) -> None:
    repo = store(db_path, make_job(link_source(), [(100, 130)]))
    store(db_path, make_job(link_source(), [(100, 130)], job_id="job2"))
    engine.renderer.block_on = 1
    worker = JobWorker(engine.runner)
    worker.start()
    worker.enqueue("job1")
    worker.enqueue("job2")
    assert engine.renderer.blocked.wait(10)
    worker.stop()
    assert [job.status for job in repo.active()] == [JobStatus.QUEUED, JobStatus.QUEUED]
    assert len(engine.renderer.requests) == 1


def test_the_cancel_button_still_cancels_a_running_job(engine: Engine, db_path: Path) -> None:
    repo = store(db_path, make_job(link_source(), [(100, 130)]))
    engine.renderer.block_on = 1
    worker = JobWorker(engine.runner)
    worker.start()
    worker.enqueue("job1")
    assert engine.renderer.blocked.wait(10)
    assert worker.cancel("job1")
    assert worker.wait_until_idle(10)
    worker.stop()
    job = repo.get("job1")
    assert job is not None and job.status is JobStatus.CANCELLED
    assert ResumeJobs(repo, JobWorker(engine.runner), engine.folders).execute() == 0


@pytest.mark.parametrize("error", [StepFailedError("ffmpeg_failed", "killed"), OSError("pipe")])
def test_a_step_that_breaks_while_the_app_closes_has_not_failed(
    engine: Engine, db_path: Path, error: Exception
) -> None:
    token = CancelToken()

    def break_while_closing(*_: object) -> None:
        """Fail as a child does when the app closes."""
        token.interrupt()
        raise error

    engine.renderer.render = break_while_closing  # type: ignore[method-assign,assignment]
    repo = store(db_path, make_job(link_source(), [(100, 130)]))
    run(engine, db_path, token=token)
    job = repo.get("job1")
    assert job is not None and job.status is JobStatus.QUEUED
    assert job.clips[0].status is ClipStatus.QUEUED and job.clips[0].error is None


def test_the_first_reason_to_stop_counts() -> None:
    cancelled_first = CancelToken()
    cancelled_first.cancel()
    cancelled_first.interrupt()
    assert cancelled_first.cancelled and not cancelled_first.interrupted
    closing_first = CancelToken()
    closing_first.interrupt()
    closing_first.cancel()
    assert closing_first.cancelled and closing_first.interrupted


def test_the_pieces_of_an_interrupted_download_are_not_used_and_are_deleted(
    engine: Engine,
) -> None:
    engine.folders.cache.mkdir(parents=True)
    pieces = ["youtube_a.f137.mp4", "youtube_a.temp.mp4", "youtube_a.mp4.part-Frag3"]
    pieces += ["youtube_a.mp4.ytdl", "youtube_a.f140.m4a.part"]
    for name in [*pieces, "youtube_b.mp4"]:
        (engine.folders.cache / name).write_bytes(b"x")
    assert find_cached(engine.folders.cache, "youtube_a") is None
    cleanup_leftovers(engine.folders)
    assert [path.name for path in engine.folders.cache.iterdir()] == ["youtube_b.mp4"]


def test_cleanup_leftovers_never_touches_finished_clips(engine: Engine) -> None:
    engine.folders.output.mkdir(parents=True)
    (engine.folders.output / "keep_clip1.mp4").write_bytes(b"x")
    cleanup_leftovers(engine.folders)
    assert (engine.folders.output / "keep_clip1.mp4").exists()
