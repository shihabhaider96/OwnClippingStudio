"""SQLite storage of "Find moments": the search, the transcripts and measured speeds."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.captions import CaptionWord
from app.domain.moment_job import (
    MomentSession,
    MomentStatus,
    Rates,
    SearchWork,
    Transcript,
    TranscriptKey,
)
from app.domain.moment_signals import ReplaySegment, SoundSecond
from app.domain.moments import Candidate, Moment, MomentCategory
from app.infrastructure import database
from app.infrastructure.source_repository import source_from_json, source_to_json

_RATES_PREFIX = "moments.rates."


def _now() -> str:
    """The current time as text, for `updated_at`."""
    return datetime.now(UTC).isoformat()


def _candidate(data: dict[str, Any]) -> Candidate:
    """Rebuild a candidate."""
    return Candidate(**{**data, "category": MomentCategory(data["category"])})


def _moment(data: dict[str, Any]) -> Moment:
    """Rebuild a moment."""
    cold_open = data.get("cold_open")
    return Moment(
        **{
            **data,
            "category": MomentCategory(data["category"]),
            "cold_open": tuple(cold_open) if cold_open else None,
        }
    )


def _work(data: dict[str, Any]) -> SearchWork:
    """Rebuild the saved work of a search."""
    replays, to_review = data["replays"], data["to_review"]
    return SearchWork(
        replays=None if replays is None else tuple(ReplaySegment(**r) for r in replays),
        windows_done=data["windows_done"],
        candidates=tuple(_candidate(c) for c in data["candidates"]),
        to_review=None if to_review is None else tuple(_candidate(c) for c in to_review),
        reviewed=data["reviewed"],
        checked=tuple(_moment(m) for m in data["checked"]),
    )


def session_to_json(session: MomentSession) -> str:
    """Serialize the search of a video."""
    return json.dumps(
        {
            "source": source_to_json(session.source),
            "language": session.language.value,
            "quality": session.quality.value,
            "status": session.status.value,
            "error": session.error,
            "revision": session.revision,
            "work": asdict(session.work),
            "moments": [asdict(moment) for moment in session.moments],
            "show_more": session.show_more,
            "variation": session.variation,
        },
        ensure_ascii=False,
    )


def session_from_json(document: str) -> MomentSession:
    """Rebuild the search of a video."""
    data = json.loads(document)
    return MomentSession(
        source=source_from_json(data["source"]),
        language=CaptionLanguage(data["language"]),
        quality=CaptionQuality(data["quality"]),
        status=MomentStatus(data["status"]),
        error=data["error"],
        revision=data["revision"],
        work=_work(data["work"]),
        moments=tuple(_moment(m) for m in data["moments"]),
        show_more=data.get("show_more", False),
        variation=data.get("variation", 0),
    )


def _transcript(row: sqlite3.Row) -> Transcript:
    """A `Transcript` from its row."""
    key = TranscriptKey(
        row["video"], CaptionQuality(row["quality"]), CaptionLanguage(row["language"])
    )
    return Transcript(
        key=key,
        cuts=tuple(json.loads(row["cuts"])),
        pieces_done=row["pieces_done"],
        spoken=row["spoken"],
        words=tuple(CaptionWord(*word) for word in json.loads(row["words"])),
        sound=tuple(SoundSecond(*second) for second in json.loads(row["sound"])),
    )


class _Store:
    """A connection per call, because requests and the search run in different threads."""

    def __init__(self, db_path: Path) -> None:
        """Remember where the database file is."""
        self._db_path = db_path

    def _rows(self, query: str, values: tuple[object, ...] = ()) -> list[sqlite3.Row]:
        """Run a read."""
        connection = database.connect(self._db_path)
        try:
            return connection.execute(query, values).fetchall()
        finally:
            connection.close()

    def _write(self, query: str, values: tuple[object, ...]) -> None:
        """Run a write in a transaction."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(query, values)
        finally:
            connection.close()


class SqliteMomentRepository(_Store):
    """The search of the current video (one row)."""

    def current(self) -> MomentSession | None:
        """The stored session, or `None`."""
        rows = self._rows("SELECT document FROM moment_session WHERE id = 1")
        return session_from_json(rows[0]["document"]) if rows else None

    def save(self, session: MomentSession) -> None:
        """Replace the stored session."""
        self._write(
            "INSERT INTO moment_session (id, document, updated_at) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET document = excluded.document, "
            "updated_at = excluded.updated_at",
            (session_to_json(session), _now()),
        )


class SqliteTranscriptRepository(_Store):
    """Transcripts, one per video, speech model and language choice."""

    def get(self, key: TranscriptKey) -> Transcript | None:
        """The saved transcript, or `None`."""
        rows = self._rows(
            "SELECT * FROM transcripts WHERE video = ? AND quality = ? AND language = ?",
            (key.video, key.quality.value, key.language.value),
        )
        return _transcript(rows[0]) if rows else None

    def complete_for(self, video: str) -> list[Transcript]:
        """The finished transcripts of a video, newest first."""
        rows = self._rows(
            "SELECT * FROM transcripts WHERE video = ? ORDER BY updated_at DESC, rowid DESC",
            (video,),
        )
        return [found for found in map(_transcript, rows) if found.is_complete]

    def save(self, transcript: Transcript) -> None:
        """Insert or replace a transcript."""
        key = transcript.key
        words = [[w.text, w.start_ms, w.end_ms] for w in transcript.words]
        sound = [[round(s.loudness, 1), round(s.reaction, 3)] for s in transcript.sound]
        self._write(
            "INSERT OR REPLACE INTO transcripts (video, quality, language, spoken, cuts, "
            "pieces_done, words, sound, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                key.video,
                key.quality.value,
                key.language.value,
                transcript.spoken,
                json.dumps(list(transcript.cuts)),
                transcript.pieces_done,
                json.dumps(words, ensure_ascii=False),
                json.dumps(sound),
                _now(),
            ),
        )


class SqliteResultRepository(_Store):
    """Finished results, so that the same video gives the same moments."""

    def get(self, key: TranscriptKey, version: int) -> SearchWork | None:
        """The kept result made with prompts of this version, or `None`."""
        rows = self._rows(
            "SELECT work FROM moment_results "
            "WHERE video = ? AND quality = ? AND language = ? AND version = ?",
            (key.video, key.quality.value, key.language.value, version),
        )
        return _work(json.loads(rows[0]["work"])) if rows else None

    def save(self, key: TranscriptKey, version: int, work: SearchWork) -> None:
        """Keep a result, replacing an earlier one."""
        self._write(
            "INSERT OR REPLACE INTO moment_results (video, quality, language, version, work, "
            "updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                key.video,
                key.quality.value,
                key.language.value,
                version,
                json.dumps(asdict(work), ensure_ascii=False),
                _now(),
            ),
        )


class SqliteRateRepository(_Store):
    """Measured speeds, in the same key/value table as the other app settings."""

    def rates(self, name: str) -> Rates | None:
        """What was measured under `name`, or `None`."""
        rows = self._rows("SELECT value FROM app_settings WHERE key = ?", (_RATES_PREFIX + name,))
        return Rates(*json.loads(rows[0]["value"])) if rows else None

    def save_rates(self, name: str, rates: Rates) -> None:
        """Remember a measurement."""
        self._write(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (_RATES_PREFIX + name, json.dumps([rates.speech, rates.model])),
        )
