"""Tests for choosing and moving the folders, on temporary folders only."""

import threading
from pathlib import Path

import pytest

from app.application.folders import FolderDefaults, FolderService, MoveStatus
from app.application.job_ports import Cancelled, CancelToken, ProgressCallback
from app.application.storage_ports import FolderMove
from app.domain.job import JobError, JobErrorCode
from app.domain.storage import WORK_MARKER, FolderNote, StorageError, StorageErrorCode
from app.infrastructure import database
from app.infrastructure.folder_system import LocalFolderSystem
from app.infrastructure.job_repository import SqliteJobRepository
from app.infrastructure.storage_settings import SqliteStorageSettings
from app.runtime import Runtime
from tests.job_fakes import FakeDisk, link_source, make_engine, make_job, make_runtime


class GhostDrive(LocalFolderSystem):
    """A file system on which every folder named `ghost` is on a missing drive."""

    def drive_exists(self, path: Path) -> bool:
        """The drive of a `ghost` path is not there."""
        return "ghost" not in path.parts


class HeldMove(GhostDrive):
    """A move that waits until the test lets it go (or the app stops it)."""

    def __init__(self) -> None:
        """Start unreleased."""
        super().__init__()
        self.release = threading.Event()

    def move(
        self, old: Path, new: Path, on_progress: ProgressCallback, cancel: CancelToken
    ) -> FolderMove:
        """Wait, then move as usual."""
        while not self.release.wait(0.01):
            cancel.raise_if_cancelled()
        return super().move(old, new, on_progress, cancel)


def put(path: Path, content: bytes = b"data") -> Path:
    """Write a file, making its folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


class Studio:
    """A folder service over temporary folders."""

    def __init__(self, tmp_path: Path) -> None:
        """The old places: a data folder with the database and a Videos folder."""
        self.root = tmp_path
        self.data = tmp_path / "project"
        self.videos = tmp_path / "Videos"
        self.data.mkdir()
        connection = database.connect(self.data / "jobs.db")
        try:
            database.migrate(connection)
        finally:
            connection.close()
        self.settings = SqliteStorageSettings(self.data / "jobs.db")
        self.jobs = SqliteJobRepository(self.data / "jobs.db")
        self.disk = FakeDisk()
        engine = make_engine(self.data, self.data / "jobs.db")
        engine.folders.output = self.videos
        self.runtime: Runtime = make_runtime(engine)
        self.folders = engine.folders

    def service(
        self, preferred: Path | None = None, system: LocalFolderSystem | None = None
    ) -> FolderService:
        """A service as a fresh start of the app builds it; `preferred` stands for drive F."""
        self.folders.work, self.folders.output = self.data, self.videos
        defaults = FolderDefaults(
            self.data,
            self.videos,
            preferred / "Data" if preferred else None,
            preferred / "Clips" if preferred else None,
        )
        return FolderService(
            self.settings,
            self.folders,
            defaults,
            system or GhostDrive(),
            self.disk,
            self.jobs,
            self.runtime.captions,
            self.runtime.previews,
            self.runtime.slot,
        )

    def start(self, preferred: Path | None = None) -> FolderService:
        """Choose the folders and run any pending move to its end."""
        service = self.service(preferred)
        service.apply_saved()
        service.move_pending()
        assert service.wait_until_idle(10)
        return service


@pytest.fixture
def studio(tmp_path: Path) -> Studio:
    """A fresh set of folders."""
    return Studio(tmp_path)


def test_a_first_start_uses_the_preferred_folders(studio: Studio) -> None:
    preferred = studio.root / "F"
    service = studio.start(preferred)
    assert studio.folders.work == preferred / "Data"
    assert studio.folders.output == preferred / "Clips"
    assert (preferred / "Data" / WORK_MARKER).is_file()
    assert studio.folders.is_clip_location(studio.videos / "old.mp4")
    assert service.view().work.note is None


def test_a_first_start_takes_models_and_downloads_along(studio: Studio) -> None:
    model = put(studio.data / "models" / "face.tflite")
    kept = put(studio.data / "cache" / "youtube_abc.mp4", b"video")
    put(studio.data / "models" / "half.bin.part")
    put(studio.data / "temp" / "scratch")
    preferred = studio.root / "F"
    service = studio.start(preferred)
    target = preferred / "Data"
    assert service.move_state().status is MoveStatus.DONE
    assert studio.folders.work == target
    assert (target / "models" / "face.tflite").is_file()
    assert (target / "cache" / "youtube_abc.mp4").read_bytes() == b"video"
    assert not (target / "models" / "half.bin.part").exists()
    assert not model.exists() and not kept.exists()
    assert not (studio.data / "models").exists() and not (studio.data / "temp").exists()
    assert (studio.data / "jobs.db").is_file()
    # The next start finds the work folder where it is.
    again = studio.start(preferred)
    assert studio.folders.work == target and again.move_state().status is MoveStatus.IDLE


def test_without_the_drive_the_old_folders_are_used_and_that_is_said(studio: Studio) -> None:
    service = studio.start(studio.root / "ghost")
    assert (studio.folders.work, studio.folders.output) == (studio.data, studio.videos)
    view = service.view()
    assert view.work.note is FolderNote.DRIVE_MISSING
    assert view.clips.note is FolderNote.DRIVE_MISSING
    assert view.clips.wanted == studio.root / "ghost" / "Clips"
    assert studio.settings.work_folder() is None


def test_a_saved_folder_on_a_missing_drive_stays_saved(studio: Studio) -> None:
    gone = studio.root / "ghost" / "clips"
    studio.settings.set_clips_folder(str(gone))
    service = studio.start()
    assert studio.folders.output == studio.videos
    assert service.view().clips.note is FolderNote.DRIVE_MISSING
    assert studio.settings.clips_folder() == str(gone)


def test_a_preferred_folder_with_other_files_gets_a_subfolder(studio: Studio) -> None:
    preferred = studio.root / "F"
    theirs = put(preferred / "Data" / "temp" / "their notes.txt")
    studio.start(preferred)
    assert studio.folders.work == preferred / "Data" / "OwnClipping Data"
    assert theirs.is_file()


def test_a_saved_work_folder_that_became_something_else_is_not_used(studio: Studio) -> None:
    other = studio.root / "other"
    theirs = put(other / "temp" / "their notes.txt")
    studio.settings.set_work_folder(str(other))
    service = studio.start()
    assert studio.folders.work == studio.data
    assert service.view().work.note is FolderNote.UNAVAILABLE
    assert theirs.is_file()


def test_choosing_a_clips_folder_keeps_old_clips_reachable(studio: Studio) -> None:
    service = studio.start()
    chosen = studio.root / "new clips"
    service.choose_clips_folder(str(chosen))
    assert studio.folders.output == chosen and chosen.is_dir()
    assert studio.folders.is_clip_location(studio.videos / "talk_clip1.mp4")
    assert not studio.folders.is_clip_location(studio.root / "elsewhere.mp4")
    service.choose_clips_folder(str(studio.root / "third"))
    studio.start()
    assert studio.folders.output == studio.root / "third"
    assert studio.folders.is_clip_location(chosen / "talk_clip1.mp4")


def test_a_clips_folder_that_cannot_be_made_is_refused(studio: Studio) -> None:
    service = studio.start()
    file = put(studio.root / "a file")
    with pytest.raises(StorageError) as caught:
        service.choose_clips_folder(str(file / "inside"))
    assert caught.value.code is StorageErrorCode.NOT_WRITABLE
    assert studio.folders.output == studio.videos


def test_moving_the_work_folder_on_request(studio: Studio) -> None:
    service = studio.start()
    put(studio.data / "models" / "m" / "model.bin", b"12345")
    target = studio.root / "work"
    service.move_work_folder(str(target))
    assert service.wait_until_idle(10)
    assert service.move_state().percent == 100
    assert (target / "models" / "m" / "model.bin").read_bytes() == b"12345"
    assert studio.folders.temp == target / "temp" and studio.folders.temp.is_dir()
    assert studio.settings.work_folder() == str(target)
    # Back to the project folder, which is the app's own although it holds the database.
    service.move_work_folder(str(studio.data))
    assert service.wait_until_idle(10)
    assert studio.folders.work == studio.data
    assert (studio.data / "models" / "m" / "model.bin").is_file()
    assert not target.joinpath("models").exists()


def test_choosing_a_folder_with_other_files_moves_into_a_subfolder(studio: Studio) -> None:
    service = studio.start()
    theirs = put(studio.root / "busy" / "photo.jpg")
    service.move_work_folder(str(studio.root / "busy"))
    assert service.wait_until_idle(10)
    assert studio.folders.work == studio.root / "busy" / "OwnClipping Data"
    assert theirs.is_file()


def test_nothing_changes_while_a_job_waits(studio: Studio) -> None:
    service = studio.start()
    studio.jobs.create(make_job(link_source(), [(0, 30)]))
    for change in (service.move_work_folder, service.choose_clips_folder):
        with pytest.raises(JobError) as caught:
            change(str(studio.root / "new"))
        assert caught.value.code is JobErrorCode.BUSY
    assert studio.folders.work == studio.data


def test_nothing_changes_during_a_move(studio: Studio) -> None:
    system = HeldMove()
    service = studio.service(system=system)
    service.apply_saved()
    service.move_work_folder(str(studio.root / "one"))
    assert service.is_moving and studio.runtime.slot.busy
    with pytest.raises(JobError) as caught:
        service.choose_clips_folder(str(studio.root / "clips"))
    assert caught.value.code is JobErrorCode.BUSY
    system.release.set()
    assert service.wait_until_idle(10)
    assert studio.folders.work == studio.root / "one" and not studio.runtime.slot.busy


def test_closing_the_app_during_a_move_keeps_the_old_folder(studio: Studio) -> None:
    model = put(studio.data / "models" / "model.bin")
    system = HeldMove()
    service = studio.service(system=system)
    service.apply_saved()
    service.move_work_folder(str(studio.root / "one"))
    service.stop()
    assert service.move_state().status is MoveStatus.IDLE
    assert model.is_file() and studio.folders.work == studio.data
    assert studio.settings.work_folder() is None


def test_a_move_to_a_full_drive_is_refused(studio: Studio) -> None:
    service = studio.start()
    put(studio.data / "models" / "model.bin")
    studio.disk.same = False
    studio.disk.free = 1000
    with pytest.raises(StorageError) as caught:
        service.move_work_folder(str(studio.root / "full"))
    assert caught.value.code is StorageErrorCode.NOT_ENOUGH_SPACE
    assert studio.folders.work == studio.data


def test_copying_between_drives_reports_progress_and_deletes_only_at_the_end(
    tmp_path: Path,
) -> None:
    old, new = tmp_path / "old", tmp_path / "new"
    first = put(old / "models" / "a.bin", b"aaaa")
    second = put(old / "cache" / "b.mp4", b"bbbbbbbb")
    already = put(new / "models" / "a.bin", b"aaaa")
    seen: list[float] = []
    move = LocalFolderSystem(lambda _a, _b: False).move(
        old, new, lambda done: seen.append(done or 0.0), CancelToken()
    )
    assert first.exists() and second.exists()
    assert (new / "cache" / "b.mp4").read_bytes() == b"bbbbbbbb"
    assert seen == sorted(seen) and seen[-1] == 1.0
    move.finish()
    assert not first.exists() and not second.exists() and already.exists()
    assert not list(new.rglob("*.moving"))


@pytest.mark.parametrize("same_drive", [True, False])
def test_a_cancelled_move_puts_everything_back(tmp_path: Path, same_drive: bool) -> None:
    old, new = tmp_path / "old", tmp_path / "new"
    files = [put(old / "cache" / f"{name}.mp4", name.encode()) for name in ("a", "b", "c")]
    new.mkdir()
    token = CancelToken()
    system = LocalFolderSystem(lambda _a, _b: same_drive)
    with pytest.raises(Cancelled):
        system.move(old, new, lambda _: token.cancel(), token)
    assert [file.read_bytes() for file in files] == [b"a", b"b", b"c"]
    assert not (new / "cache").exists()


def test_a_failing_move_is_reported_and_undone(
    studio: Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = put(studio.data / "models" / "model.bin")
    service = studio.start()

    def broken(*_: object) -> None:
        """Fail as a dying drive would."""
        raise OSError("the drive went away")

    monkeypatch.setattr("app.infrastructure.folder_system.os.replace", broken)
    service.move_work_folder(str(studio.root / "broken"))
    assert service.wait_until_idle(10)
    state = service.move_state()
    assert (state.status, state.error) == (MoveStatus.FAILED, "move_failed")
    assert model.is_file() and studio.folders.work == studio.data
    assert studio.settings.work_folder() is None
