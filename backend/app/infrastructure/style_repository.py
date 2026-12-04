"""SQLite storage of the current style (one row, JSON document, tied to a video)."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.domain.caption_settings import (
    CaptionHighlight,
    CaptionLanguage,
    CaptionPosition,
    CaptionQuality,
    CaptionSettings,
    CaptionSize,
    CaptionSource,
    CaptionTemplate,
)
from app.domain.clip_style import ClipStyle
from app.domain.template_catalog import IntroTemplate, OutroTemplate
from app.infrastructure import database


def style_to_json(style: ClipStyle) -> str:
    """Serialize a style to a JSON document."""
    return json.dumps(asdict(style))


def style_from_json(document: str | None) -> ClipStyle:
    """Rebuild a style; nothing stored means no style."""
    if not document:
        return ClipStyle()
    data = json.loads(document)
    return ClipStyle(
        intro=IntroTemplate(data["intro"]),
        outro=OutroTemplate(data["outro"]),
        intro_text=data["intro_text"],
        outro_text=data["outro_text"],
        # Styles saved before captions existed have no entry.
        captions=_captions_from_data(data.get("captions")),
        ai_hook=data.get("ai_hook", True),
        cold_open=data.get("cold_open", False),
    )


def _captions_from_data(data: dict[str, Any] | None) -> CaptionSettings:
    """Rebuild the caption choices; nothing stored means no captions."""
    if data is None:
        return CaptionSettings()
    return CaptionSettings(
        template=CaptionTemplate(data["template"]),
        position=CaptionPosition(data["position"]),
        size=CaptionSize(data["size"]),
        highlight=CaptionHighlight(data["highlight"]),
        source=CaptionSource(data["source"]),
        language=CaptionLanguage(data["language"]),
        save_subtitle_file=data["save_subtitle_file"],
        # Styles saved before this choice existed used the fast model.
        quality=CaptionQuality(data.get("quality", CaptionQuality.FAST)),
    )


class SqliteStyleRepository:
    """Keeps the current style in the `style_session` table.

    A connection is opened per call because requests run in different worker threads.
    """

    def __init__(self, db_path: Path) -> None:
        """Remember where the database file is."""
        self._db_path = db_path

    def save(self, source_id: str, style: ClipStyle) -> None:
        """Replace the stored style."""
        connection = database.connect(self._db_path)
        try:
            with connection:
                connection.execute(
                    "INSERT INTO style_session (id, source_id, style, updated_at) "
                    "VALUES (1, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
                    "source_id = excluded.source_id, style = excluded.style, "
                    "updated_at = excluded.updated_at",
                    (source_id, style_to_json(style), datetime.now(UTC).isoformat()),
                )
        finally:
            connection.close()

    def current(self, source_id: str) -> ClipStyle | None:
        """The style stored for this video, or `None`."""
        connection = database.connect(self._db_path)
        try:
            row = connection.execute(
                "SELECT style FROM style_session WHERE id = 1 AND source_id = ?", (source_id,)
            ).fetchone()
        finally:
            connection.close()
        return style_from_json(row["style"]) if row else None
