"""Tests for the pure folder and graphics card rules and the starting settings."""

from pathlib import Path

import pytest

from app.config import load_settings
from app.domain.graphics import GpuReason, classify_encoder_error, pick_compute_type
from app.domain.storage import (
    WORK_MARKER,
    StorageError,
    StorageErrorCode,
    check_clips_folder,
    check_work_move,
    is_own_work_folder,
    work_folder_inside,
)

ROOT = Path.cwd().anchor
WORK = Path(ROOT) / "studio" / "data"
CLIPS = Path(ROOT) / "studio" / "clips"


def code_of(old: Path, new: Path, clips: Path = CLIPS) -> StorageErrorCode:
    """The reason a work folder move is refused."""
    with pytest.raises(StorageError) as caught:
        check_work_move(old, new, clips)
    return caught.value.code


def test_only_an_empty_or_marked_folder_is_used_as_it_is() -> None:
    assert is_own_work_folder([])
    assert is_own_work_folder([WORK_MARKER, "models", "anything"])
    assert not is_own_work_folder(["Temp", "holiday.mp4"])
    assert work_folder_inside(Path(ROOT)) == Path(ROOT) / "OwnClipping Data"


def test_a_work_folder_apart_from_the_old_one_is_accepted() -> None:
    check_work_move(WORK, Path(ROOT) / "elsewhere", CLIPS)
    # The old work folder's own parent is fine: only its subfolders are moved.
    check_work_move(WORK, WORK / "OwnClipping Data", CLIPS)


@pytest.mark.parametrize("new", [WORK / "models", WORK / "cache" / "deeper", WORK / "temp"])
def test_a_work_folder_inside_what_is_moved_is_refused(new: Path) -> None:
    assert code_of(WORK, new) is StorageErrorCode.OVERLAPPING


def test_a_work_folder_around_the_old_subfolders_is_refused() -> None:
    old = WORK / "models" / "inner"
    assert code_of(old, WORK) is StorageErrorCode.OVERLAPPING


def test_a_relative_folder_is_refused() -> None:
    assert code_of(WORK, Path("relative")) is StorageErrorCode.BAD_FOLDER
    with pytest.raises(StorageError):
        check_clips_folder(Path("clips"), WORK)


@pytest.mark.parametrize("name", ["temp", "cache", "models", "thumbnails"])
def test_clips_never_go_where_files_are_deleted(name: str) -> None:
    with pytest.raises(StorageError) as caught:
        check_clips_folder(WORK / name / "clips", WORK)
    assert caught.value.code is StorageErrorCode.OVERLAPPING
    check_clips_folder(WORK / "clips", WORK)


def test_the_best_number_format_for_an_older_card_is_chosen() -> None:
    assert pick_compute_type({"float32", "int8", "int8_float32"}) == "int8_float32"
    assert pick_compute_type({"int8", "float16"}) == "int8"
    # float16 alone is not used: it is slow on Pascal cards.
    assert pick_compute_type({"float16"}) is None


@pytest.mark.parametrize(
    ("output", "reason"),
    [
        (
            "[h264_nvenc] Driver does not support the required nvenc API version. "
            "Required: 13.1 Found: 13.0\nThe minimum required Nvidia driver for nvenc is 610.00",
            GpuReason.DRIVER_TOO_OLD,
        ),
        ("Unknown encoder 'h264_nvenc'", GpuReason.ENCODER_MISSING),
        ("[h264_nvenc] Cannot load nvEncodeAPI64.dll", GpuReason.NO_GPU),
        ("[h264_nvenc] No NVENC capable devices found", GpuReason.NO_GPU),
        ("something else", GpuReason.FAILED),
    ],
)
def test_encoder_failures_get_a_reason(output: str, reason: GpuReason) -> None:
    assert classify_encoder_error(output) is reason


def test_drive_f_is_preferred_when_running_normally(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OWNCLIPPING_DATA_DIR", raising=False)
    monkeypatch.delenv("OWNCLIPPING_OUTPUT_DIR", raising=False)
    settings = load_settings()
    assert settings.preferred_work == Path("F:/OwnClipping/Data")
    assert settings.preferred_clips == Path("F:/OwnClipping/Clips")


def test_a_test_run_never_reaches_for_drive_f(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OWNCLIPPING_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("OWNCLIPPING_OUTPUT_DIR", raising=False)
    settings = load_settings()
    assert settings.preferred_work is None and settings.preferred_clips is None
    monkeypatch.delenv("OWNCLIPPING_DATA_DIR")
    monkeypatch.setenv("OWNCLIPPING_OUTPUT_DIR", str(tmp_path / "out"))
    assert load_settings().preferred_clips is None
    assert load_settings().output_dir == tmp_path / "out"
