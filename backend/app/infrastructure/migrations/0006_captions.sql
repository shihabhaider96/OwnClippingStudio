-- The captions of the current video (one row) and the words each job clip burns in.
CREATE TABLE caption_session (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    source TEXT NOT NULL,
    ranges TEXT NOT NULL,
    captions TEXT NOT NULL,
    language TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    revision INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

ALTER TABLE clips ADD COLUMN captions TEXT;
