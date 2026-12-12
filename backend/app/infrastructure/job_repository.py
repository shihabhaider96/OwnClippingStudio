"""SQLite storage of jobs and clips. The job table is the truth for every job and clip state."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app.domain.caption_settings import CaptionLanguage
from app.domain.clip_settings import ClipRange
from app.domain.download_plan import DownloadMode
from app.domain.job import ClipJob, ClipStatus, Job, JobStatus, JobStep
from app.infrastructure import database
from app.infrastructure.caption_repository import lines_from_data, lines_to_data
from app.infrastructure.clip_settings_repository import settings_from_json, settings_to_json
from app.infrastructure.source_repository import source_from_json, source_to_json
from app.infrastructure.style_repository import style_from_json, style_to_json

_MS = 1000


def _now() -> str:
    """The current time as text, for `updated_at`."""
    return datetime.now(UTC).isoformat()


def _step(value: str | None) -> JobStep | None:
    """A stored step name as an enum (or `None`)."""
    return JobStep(value) if value else None


def _cold_open(start_ms: int | None, end_ms: int | None) -> ClipRange | None:
    """The stored cold open of a clip, if it has one."""
    if start_ms is None or end_ms is None:
        return None
    return ClipRange(start_ms / _MS, end_ms / _MS)


class SqliteJobRepository:
    """Keeps jobs in the `jobs` and `clips` tables.

    A connection is opened per call because requests and the worker run in different threads.
    """

    def __init__(self, db_path: Path) -> None:
        """Remember where the database file is."""
        self._db_path = db_path

    def create(self, job: Job) -> None:
        """Insert a new job with its clips."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(
                    "INSERT INTO jobs (id, status, source, settings, error, created_at, updated_at,"
                    " step, download_mode, keep_downloads, style)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        job.id,
                        job.status.value,
                        source_to_json(job.source),
                        settings_to_json(job.settings),
                        job.error,
                        job.created_at,
                        _now(),
                        job.step.value if job.step else None,
                        job.download_mode.value,
                        int(job.keep_downloads),
                        style_to_json(job.style),
                    ),
                )
                connection.executemany(
                    "INSERT INTO clips (id, job_id, position, status, progress, start_ms, end_ms,"
                    " output_path, error, step, captions, hook_text, cold_open_start_ms,"
                    " cold_open_end_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            clip.id,
                            job.id,
                            clip.position,
                            clip.status.value,
                            clip.progress,
                            clip.clip.start_ms,
                            clip.clip.end_ms,
                            clip.output_path,
                            clip.error,
                            None,
                            json.dumps(lines_to_data(clip.captions), ensure_ascii=False),
                            clip.hook_text,
                            clip.cold_open.start_ms if clip.cold_open else None,
                            clip.cold_open.end_ms if clip.cold_open else None,
                        )
                        for clip in job.clips
                    ],
                )
        finally:
            connection.close()

    def get(self, job_id: str) -> Job | None:
        """Return a job with its clips, or `None`."""
        connection = database.connect(self._db_path)
        try:
            row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return self._load(connection, row) if row else None
        finally:
            connection.close()

    def latest(self) -> Job | None:
        """Return the most recently created job, or `None`."""
        connection = database.connect(self._db_path)
        try:
            row = connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
            return self._load(connection, row) if row else None
        finally:
            connection.close()

    def recent(self, limit: int | None = None) -> list[Job]:
        """Return the newest jobs first; every job when `limit` is `None`."""
        connection = database.connect(self._db_path)
        try:
            rows = connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT ?",
                # SQLite reads a negative limit as "no limit".
                (-1 if limit is None else limit,),
            ).fetchall()
            return [self._load(connection, row) for row in rows]
        finally:
            connection.close()

    def active(self) -> list[Job]:
        """Return the jobs that still have work to do, oldest first."""
        connection = database.connect(self._db_path)
        try:
            rows = connection.execute(
                "SELECT * FROM jobs WHERE status IN (?, ?) ORDER BY created_at, rowid",
                (JobStatus.QUEUED.value, JobStatus.RUNNING.value),
            ).fetchall()
            return [self._load(connection, row) for row in rows]
        finally:
            connection.close()

    def created_since(self, moment: str) -> list[Job]:
        """Return the jobs created at or after `moment` (an ISO time in UTC), oldest first."""
        connection = database.connect(self._db_path)
        try:
            rows = connection.execute(
                "SELECT * FROM jobs WHERE created_at >= ? ORDER BY created_at, rowid", (moment,)
            ).fetchall()
            return [self._load(connection, row) for row in rows]
        finally:
            connection.close()

    def set_job_state(
        self, job_id: str, status: JobStatus, step: JobStep | None, error: str | None
    ) -> None:
        """Update status, step and error of a job."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(
                    "UPDATE jobs SET status = ?, step = ?, error = ?, updated_at = ? WHERE id = ?",
                    (status.value, step.value if step else None, error, _now(), job_id),
                )
        finally:
            connection.close()

    def save_clip(self, clip: ClipJob) -> None:
        """Update the state of one clip."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(
                    "UPDATE clips SET status = ?, progress = ?, step = ?, output_path = ?,"
                    " error = ? WHERE id = ?",
                    (
                        clip.status.value,
                        clip.progress,
                        clip.step.value if clip.step else None,
                        clip.output_path,
                        clip.error,
                        clip.id,
                    ),
                )
        finally:
            connection.close()

    @staticmethod
    def _load(connection: sqlite3.Connection, row: sqlite3.Row) -> Job:
        """Build a `Job` (with its clips) from a `jobs` row."""
        clip_rows = connection.execute(
            "SELECT * FROM clips WHERE job_id = ? ORDER BY position", (row["id"],)
        ).fetchall()
        clips = [
            ClipJob(
                id=clip["id"],
                job_id=clip["job_id"],
                position=clip["position"],
                clip=ClipRange(clip["start_ms"] / _MS, clip["end_ms"] / _MS),
                status=ClipStatus(clip["status"]),
                step=_step(clip["step"]),
                progress=clip["progress"],
                output_path=clip["output_path"],
                error=clip["error"],
                captions=lines_from_data(json.loads(clip["captions"] or "[]")),
                hook_text=clip["hook_text"],
                cold_open=_cold_open(clip["cold_open_start_ms"], clip["cold_open_end_ms"]),
            )
            for clip in clip_rows
        ]
        return Job(
            id=row["id"],
            source=source_from_json(row["source"]),
            settings=settings_from_json(row["settings"]),
            download_mode=DownloadMode(row["download_mode"]),
            keep_downloads=bool(row["keep_downloads"]),
            status=JobStatus(row["status"]),
            step=_step(row["step"]),
            error=row["error"],
            created_at=row["created_at"],
            clips=clips,
            style=style_from_json(row["style"]),
        )


class SqliteAppSettingsRepository:
    """Settings of the whole app, stored as key/value rows."""

    _KEEP_DOWNLOADS = "keep_downloads"
    _MY_LANGUAGE = "my_language"
    _HIDE_BAD_WORDS = "hide_bad_words"

    def __init__(self, db_path: Path) -> None:
        """Remember where the database file is."""
        self._db_path = db_path

    def _read(self, key: str) -> str | None:
        """The stored text of a setting, or `None` when it was never changed."""
        connection = database.connect(self._db_path)
        try:
            row = connection.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
        finally:
            connection.close()
        return None if row is None else str(row["value"])

    def _write(self, key: str, value: str) -> None:
        """Store the text of a setting."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )
        finally:
            connection.close()

    def keep_downloads(self) -> bool:
        """Whether full downloads are kept ("Keep downloaded videos"); off by default."""
        return self._read(self._KEEP_DOWNLOADS) == "1"

    def set_keep_downloads(self, value: bool) -> None:
        """Change "Keep downloaded videos"."""
        self._write(self._KEEP_DOWNLOADS, "1" if value else "0")

    def my_language(self) -> CaptionLanguage:
        """The language chosen as "My videos are usually in"; Auto until chosen."""
        stored = self._read(self._MY_LANGUAGE)
        try:
            return CaptionLanguage(stored) if stored else CaptionLanguage.AUTO
        except ValueError:
            return CaptionLanguage.AUTO

    def set_my_language(self, value: CaptionLanguage) -> None:
        """Change "My videos are usually in"."""
        self._write(self._MY_LANGUAGE, value.value)

    def hide_bad_words(self) -> bool:
        """Whether offensive words are masked in captions; on unless switched off."""
        return self._read(self._HIDE_BAD_WORDS) != "0"

    def set_hide_bad_words(self, value: bool) -> None:
        """Change "Hide bad words in captions"."""
        self._write(self._HIDE_BAD_WORDS, "1" if value else "0")
