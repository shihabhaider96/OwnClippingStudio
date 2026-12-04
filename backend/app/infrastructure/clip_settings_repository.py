"""SQLite storage of the current clip settings (one row, JSON document)."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.domain.clip_settings import ClipRange, ClipSettings, OutputMode, SplitMode
from app.infrastructure import database


def settings_to_json(settings: ClipSettings) -> str:
    """Serialize settings to a JSON document."""
    return json.dumps(asdict(settings))


def settings_from_json(document: str) -> ClipSettings:
    """Rebuild settings from the stored JSON document."""
    data: dict[str, Any] = json.loads(document)
    data["split_mode"] = SplitMode(data["split_mode"])
    data["output_mode"] = OutputMode(data["output_mode"])
    for name in ("manual_clips", "moment_clips"):
        data[name] = tuple(ClipRange(**clip) for clip in data.get(name, ()))
    data["moment_ids"] = tuple(data.get("moment_ids", ()))
    return ClipSettings(**data)


class SqliteClipSettingsRepository:
    """Keeps the current settings in the `clip_settings_session` table.

    A connection is opened per call because requests run in different worker threads.
    """

    def __init__(self, db_path: Path) -> None:
        """Remember where the database file is."""
        self._db_path = db_path

    def save(self, settings: ClipSettings) -> None:
        """Replace the stored settings."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(
                    "INSERT INTO clip_settings_session (id, settings, updated_at) "
                    "VALUES (1, ?, ?) ON CONFLICT(id) DO UPDATE SET "
                    "settings = excluded.settings, updated_at = excluded.updated_at",
                    (settings_to_json(settings), datetime.now(UTC).isoformat()),
                )
        finally:
            connection.close()

    def current(self) -> ClipSettings | None:
        """Return the stored settings, or `None`."""
        connection = database.connect(self._db_path)
        try:
            row = connection.execute(
                "SELECT settings FROM clip_settings_session WHERE id = 1"
            ).fetchone()
        finally:
            connection.close()
        return settings_from_json(row["settings"]) if row else None

    def clear(self) -> None:
        """Delete the stored settings."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute("DELETE FROM clip_settings_session")
        finally:
            connection.close()
