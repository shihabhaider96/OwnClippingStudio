"""The saved folder and graphics card choices, in the same key/value table as other app settings."""

from __future__ import annotations

import json
from pathlib import Path

from app.infrastructure import database

_CLIPS = "clips_folder"
_WORK = "work_folder"
_USED_CLIPS = "used_clips_folders"
_USE_GPU = "use_gpu"
_UPSERT = (
    "INSERT INTO app_settings (key, value) VALUES (?, ?) "
    "ON CONFLICT(key) DO UPDATE SET value = excluded.value"
)


class SqliteStorageSettings:
    """Reads and writes the choices."""

    def __init__(self, db_path: Path) -> None:
        """Remember where the database file is."""
        self._db_path = db_path

    def clips_folder(self) -> str | None:
        """The chosen clips folder, or `None` while the default applies."""
        return self._read(_CLIPS)

    def set_clips_folder(self, path: str) -> None:
        """Choose the clips folder."""
        self._write(_CLIPS, path)

    def work_folder(self) -> str | None:
        """The work folder in use since it was first set up, or `None`."""
        return self._read(_WORK)

    def set_work_folder(self, path: str) -> None:
        """Remember the work folder."""
        self._write(_WORK, path)

    def used_clips_folders(self) -> list[str]:
        """Every folder clips were written into."""
        text = self._read(_USED_CLIPS)
        return list(json.loads(text)) if text else []

    def remember_clips_folder(self, path: str) -> None:
        """Add a folder to the ones clips may be played from."""
        known = self.used_clips_folders()
        if path not in known:
            self._write(_USED_CLIPS, json.dumps([*known, path], ensure_ascii=False))

    def use_gpu(self) -> bool:
        """The "Use graphics card" switch; on by default."""
        return self._read(_USE_GPU) != "0"

    def set_use_gpu(self, value: bool) -> None:
        """Change the switch."""
        self._write(_USE_GPU, "1" if value else "0")

    def _read(self, key: str) -> str | None:
        """One stored value."""
        connection = database.connect(self._db_path)
        try:
            row = connection.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
        finally:
            connection.close()
        return None if row is None else str(row["value"])

    def _write(self, key: str, value: str) -> None:
        """Insert or replace one value."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(_UPSERT, (key, value))
        finally:
            connection.close()
