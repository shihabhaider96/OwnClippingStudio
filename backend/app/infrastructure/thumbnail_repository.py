"""SQLite storage of Shorts thumbnails: one JSON document per clip."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.domain.thumbnail import Candidate, Design, Region, ThumbnailRecord, ThumbnailTemplate
from app.infrastructure import database


def _record(clip_id: str, data: dict[str, Any]) -> ThumbnailRecord:
    """A stored document as a domain record."""
    frames = tuple(
        Candidate(f["time"], Region(**f["face"]) if f["face"] else None, f["score"])
        for f in data["frames"]
    )
    design = data["design"]
    return ThumbnailRecord(
        clip_id=clip_id,
        frames=frames,
        design=Design(
            design["frame"],
            ThumbnailTemplate(design["template"]),
            design["text"],
            design["highlight"],
        ),
        default_text=data["default_text"],
        path=data["path"],
        version=data["version"],
        error=data["error"],
    )


class SqliteThumbnailRepository:
    """Keeps thumbnail records in `clip_thumbnails`."""

    def __init__(self, db_path: Path) -> None:
        """Remember where the database file is."""
        self._db_path = db_path

    def get(self, clip_id: str) -> ThumbnailRecord | None:
        """The record of a clip, or `None`."""
        connection = database.connect(self._db_path)
        try:
            row = connection.execute(
                "SELECT document FROM clip_thumbnails WHERE clip_id = ?", (clip_id,)
            ).fetchone()
        finally:
            connection.close()
        return _record(clip_id, json.loads(row["document"])) if row else None

    def save(self, record: ThumbnailRecord) -> None:
        """Store (or replace) the record of a clip."""
        data = asdict(record)
        del data["clip_id"]
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(
                    "INSERT INTO clip_thumbnails (clip_id, document, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(clip_id) DO UPDATE SET document = excluded.document, "
                    "updated_at = excluded.updated_at",
                    (
                        record.clip_id,
                        json.dumps(data, ensure_ascii=False),
                        datetime.now(UTC).isoformat(),
                    ),
                )
        finally:
            connection.close()

    def delete(self, clip_id: str) -> None:
        """Forget the record of a clip."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute("DELETE FROM clip_thumbnails WHERE clip_id = ?", (clip_id,))
        finally:
            connection.close()
