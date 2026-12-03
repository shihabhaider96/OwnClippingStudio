"""SQLite storage of the current source (one row, JSON document)."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.domain.source import LiveStatus, Source, SourceKind
from app.infrastructure import database


def source_to_json(source: Source) -> str:
    """Serialize a source to a JSON document."""
    return json.dumps(asdict(source))


def source_from_json(document: str) -> Source:
    """Rebuild a source from the stored JSON document."""
    data: dict[str, Any] = json.loads(document)
    data["kind"] = SourceKind(data["kind"])
    data["live_status"] = LiveStatus(data["live_status"])
    data["available_heights"] = tuple(data.get("available_heights", ()))
    return Source(**data)


class SqliteSourceRepository:
    """Keeps the current source in the `source_session` table.

    A connection is opened per call: requests run in different worker threads and SQLite
    connections must not be shared between threads.
    """

    def __init__(self, db_path: Path) -> None:
        """Remember where the database file is."""
        self._db_path = db_path

    def save(self, source: Source) -> None:
        """Replace the current source."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(
                    "INSERT INTO source_session (id, source, updated_at) VALUES (1, ?, ?) "
                    "ON CONFLICT(id) DO UPDATE SET source = excluded.source, "
                    "updated_at = excluded.updated_at",
                    (source_to_json(source), datetime.now(UTC).isoformat()),
                )
        finally:
            connection.close()

    def current(self) -> Source | None:
        """Return the current source, or `None` when there is none."""
        connection = database.connect(self._db_path)
        try:
            row = connection.execute("SELECT source FROM source_session WHERE id = 1").fetchone()
        finally:
            connection.close()
        return source_from_json(row["source"]) if row else None

    def clear(self) -> None:
        """Delete the current source."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute("DELETE FROM source_session")
        finally:
            connection.close()
