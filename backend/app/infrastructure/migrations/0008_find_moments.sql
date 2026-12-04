-- "Find moments": the search of the current video, saved transcripts (kept per video, so nothing is
-- transcribed twice), and what a clip made from a moment plays and says first.
CREATE TABLE moment_session (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    document   TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE transcripts (
    video       TEXT NOT NULL,
    quality     TEXT NOT NULL,
    language    TEXT NOT NULL,
    spoken      TEXT,
    cuts        TEXT NOT NULL,
    pieces_done INTEGER NOT NULL,
    words       TEXT NOT NULL,
    sound       TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    PRIMARY KEY (video, quality, language)
);

ALTER TABLE clips ADD COLUMN hook_text TEXT NOT NULL DEFAULT '';
ALTER TABLE clips ADD COLUMN cold_open_start_ms INTEGER;
ALTER TABLE clips ADD COLUMN cold_open_end_ms INTEGER;
