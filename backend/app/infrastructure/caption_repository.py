"""SQLite storage of the captions of the current video (one row)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.domain.caption_job import CaptionSession, CaptionStatus
from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.captions import CaptionLine, Captions, CaptionWord, ClipCaptions
from app.domain.clip_settings import ClipRange
from app.infrastructure import database
from app.infrastructure.source_repository import source_from_json, source_to_json


def lines_to_data(lines: Sequence[CaptionLine]) -> list[list[dict[str, Any]]]:
    """Caption lines as plain lists of words, ready for JSON."""
    return [[asdict(word) for word in line.words] for line in lines]


def lines_from_data(data: list[list[dict[str, Any]]]) -> tuple[CaptionLine, ...]:
    """Rebuild caption lines."""
    return tuple(CaptionLine(tuple(CaptionWord(**word) for word in line)) for line in data)


def _captions_to_json(captions: Captions) -> str:
    """Serialize the captions of all clips."""
    clips = [
        {
            "clip_number": clip.clip_number,
            "lines": lines_to_data(clip.lines),
            "unmasked": list(clip.unmasked),
        }
        for clip in captions.clips
    ]
    return json.dumps({"fingerprint": captions.fingerprint, "clips": clips}, ensure_ascii=False)


def _captions_from_json(document: str) -> Captions:
    """Rebuild the captions of all clips."""
    data = json.loads(document)
    return Captions(
        data["fingerprint"],
        tuple(
            ClipCaptions(
                clip["clip_number"],
                lines_from_data(clip["lines"]),
                tuple(clip.get("unmasked", ())),
            )
            for clip in data["clips"]
        ),
    )


class SqliteCaptionRepository:
    """Keeps the current captions in the `caption_session` table.

    A connection is opened per call because requests and the caption job run in different threads.
    """

    def __init__(self, db_path: Path) -> None:
        """Remember where the database file is."""
        self._db_path = db_path

    def current(self) -> CaptionSession | None:
        """The stored session, or `None`."""
        connection = database.connect(self._db_path)
        try:
            row = connection.execute("SELECT * FROM caption_session WHERE id = 1").fetchone()
        finally:
            connection.close()
        if row is None:
            return None
        return CaptionSession(
            source=source_from_json(row["source"]),
            ranges=tuple(ClipRange(start, end) for start, end in json.loads(row["ranges"])),
            captions=_captions_from_json(row["captions"]),
            language=CaptionLanguage(row["language"]),
            status=CaptionStatus(row["status"]),
            error=row["error"],
            revision=row["revision"],
            quality=CaptionQuality(row["quality"]),
        )

    def save(self, session: CaptionSession) -> None:
        """Replace the stored session."""
        values = (
            source_to_json(session.source),
            json.dumps([[clip.start, clip.end] for clip in session.ranges]),
            _captions_to_json(session.captions),
            session.language.value,
            session.status.value,
            session.error,
            session.revision,
            datetime.now(UTC).isoformat(),
            session.quality.value,
        )
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(
                    "INSERT OR REPLACE INTO caption_session (id, source, ranges, captions,"
                    " language, status, error, revision, updated_at, quality)"
                    " VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    values,
                )
        finally:
            connection.close()
