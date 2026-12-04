"""Tests for the download choice, disk estimate, progress math and the progress throttle."""

import pytest

from app.domain import disk_estimate as de
from app.domain.clip_settings import ClipRange
from app.domain.download_plan import (
    DownloadMode,
    cache_key,
    choose_download_mode,
    covered_seconds,
    padded_range,
)
from app.domain.job import (
    JobStatus,
    JobStep,
    ProgressThrottle,
    clip_fraction,
    job_percent,
)


def clips(count: int, length: int = 30, gap: int = 0) -> list[ClipRange]:
    """`count` clips of `length` seconds, `gap` seconds apart."""
    return [ClipRange(i * (length + gap), i * (length + gap) + length) for i in range(count)]


def mode(clip_list: list[ClipRange], total: int = 3600, **kwargs: bool) -> DownloadMode:
    """`choose_download_mode` with defaults for the flags."""
    flags = {"is_local_file": False, "keep_downloads": False, "cached": False, **kwargs}
    return choose_download_mode(clip_list, total, **flags)


def test_padding_is_three_seconds_and_stays_inside_the_video() -> None:
    assert padded_range(ClipRange(100, 130), 3600) == (97, 133)
    assert padded_range(ClipRange(1, 30), 3600) == (0, 33)
    assert padded_range(ClipRange(3590, 3600), 3600) == (3587, 3600)


def test_covered_seconds_counts_overlaps_once() -> None:
    assert covered_seconds([ClipRange(10, 20), ClipRange(15, 40)], 100) == 36  # 7..43
    assert covered_seconds([ClipRange(10, 20), ClipRange(60, 70)], 100) == 32
    assert covered_seconds([], 100) == 0


def test_a_few_short_clips_download_only_sections() -> None:
    assert mode(clips(5, gap=300)) is DownloadMode.SECTIONS


def test_clips_covering_more_than_40_percent_download_the_video_once() -> None:
    assert mode(clips(10, 150, 0), 3600) is DownloadMode.FULL  # 1500 + padding of 3600 is 41.7 %
    assert mode(clips(10, 140, 0), 3600) is DownloadMode.SECTIONS  # 1400 + padding is 38.9 %


def test_more_than_15_clips_download_the_video_once() -> None:
    assert mode(clips(16, 10, 400), 100_000) is DownloadMode.FULL
    assert mode(clips(15, 10, 400), 100_000) is DownloadMode.SECTIONS


def test_local_file_cache_and_keep_downloads_win() -> None:
    assert mode(clips(30), is_local_file=True) is DownloadMode.LOCAL_FILE
    assert mode(clips(2, gap=500), cached=True) is DownloadMode.CACHED
    assert mode(clips(2, gap=500), keep_downloads=True) is DownloadMode.FULL


def test_cache_key_is_stable_and_safe() -> None:
    assert cache_key("abc123", "https://x") == "youtube_abc123"
    key = cache_key(None, "https://example.com/v?x=1")
    assert key == cache_key(None, "https://example.com/v?x=1")
    assert key != cache_key(None, "https://example.com/v?x=2")
    assert key.startswith("url_")
    assert all(ch.isalnum() or ch == "_" for ch in key)


def test_disk_estimate_by_mode() -> None:
    list_ = clips(3, 30, 600)
    sections = de.estimate_job(list_, 3600, DownloadMode.SECTIONS, 1080)
    full = de.estimate_job(list_, 3600, DownloadMode.FULL, 1080)
    assert sections.download_bytes == 36 * 750_000  # the biggest padded section only
    assert full.download_bytes == 3600 * 750_000
    assert sections.output_bytes == full.output_bytes == 90 * de.OUTPUT_BYTES_PER_SECOND
    for free in (DownloadMode.LOCAL_FILE, DownloadMode.CACHED):
        assert de.estimate_job(list_, 3600, free, 1080).download_bytes == 0


def test_download_rate_by_height() -> None:
    assert de.download_bytes_per_second(360) < de.download_bytes_per_second(720)
    assert de.download_bytes_per_second(2160) == de.download_bytes_per_second(1080)
    assert de.download_bytes_per_second(None) == de.download_bytes_per_second(1080)


def test_find_shortage_is_none_when_it_fits_and_names_the_full_drive_when_not() -> None:
    estimate = de.DiskEstimate(download_bytes=10 * 1024**3, output_bytes=1024**3)
    need, _ = de.required_bytes(estimate, same_drive=True)
    assert de.find_shortage(estimate, free_download=need, free_output=0, same_drive=True) is None
    short = de.find_shortage(estimate, free_download=need - 5, free_output=0, same_drive=True)
    assert short == (need, need - 5)


def test_find_shortage_checks_both_drives_when_they_differ() -> None:
    estimate = de.DiskEstimate(download_bytes=1000, output_bytes=2000)
    need_download, need_output = de.required_bytes(estimate, same_drive=False)
    fits = de.find_shortage(
        estimate, free_download=need_download, free_output=need_output, same_drive=False
    )
    assert fits is None
    output_full = de.find_shortage(
        estimate, free_download=need_download, free_output=need_output - 7, same_drive=False
    )
    assert output_full == (need_output, need_output - 7)
    download_full = de.find_shortage(
        estimate, free_download=need_download - 3, free_output=need_output, same_drive=False
    )
    assert download_full == (need_download, need_download - 3)


def test_clip_fraction_follows_the_steps() -> None:
    assert clip_fraction(JobStep.DOWNLOADING, 0.0, True) == 0
    assert clip_fraction(JobStep.DOWNLOADING, 1.0, True) == pytest.approx(0.3)
    assert clip_fraction(JobStep.FINDING_SPEAKER, 0.5, True) == pytest.approx(0.4)
    assert clip_fraction(JobStep.CREATING, 0.0, True) == pytest.approx(0.5)
    assert clip_fraction(JobStep.CREATING, 1.0, True) == pytest.approx(1.0)
    assert clip_fraction(JobStep.CREATING, 0.0, False) == pytest.approx(0.3)
    assert clip_fraction(JobStep.CREATING, 5.0, False) == pytest.approx(1.0)


def test_job_percent() -> None:
    assert job_percent(0, 4, 0.0, None) == 0
    assert job_percent(1, 4, 0.5, None) == pytest.approx(37.5)
    assert job_percent(4, 4, 0.0, None) == 100
    assert job_percent(0, 4, 0.0, 0.5) == pytest.approx(20)
    assert job_percent(0, 4, 0.0, 1.0) == pytest.approx(40)
    assert job_percent(4, 4, 0.0, 1.0) == pytest.approx(100)
    assert job_percent(0, 0, 0.0, None) == 0


def test_job_status_is_active_until_it_ends() -> None:
    assert JobStatus.QUEUED.is_active and JobStatus.RUNNING.is_active
    assert not any(s.is_active for s in (JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELLED))


class Clock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        """Start at an arbitrary moment."""
        self.now = 100.0

    def __call__(self) -> float:
        """The current fake time."""
        return self.now


def test_throttle_lets_two_ticks_per_second_through() -> None:
    clock = Clock()
    throttle = ProgressThrottle(0.5, clock)
    assert throttle.allow("clip1:creating")
    results = []
    for _ in range(8):
        clock.now += 0.125  # exact in binary, so the 0.5 second mark is hit exactly
        results.append(throttle.allow("clip1:creating"))
    assert results.count(True) == 2
    assert results[3] and results[7]


def test_throttle_never_swallows_a_change_of_step_or_the_end() -> None:
    clock = Clock()
    throttle = ProgressThrottle(0.5, clock)
    assert throttle.allow("clip1:downloading")
    assert not throttle.allow("clip1:downloading")
    assert throttle.allow("clip1:creating")
    assert not throttle.allow("clip1:creating")
    assert throttle.allow("clip1:creating", force=True)
