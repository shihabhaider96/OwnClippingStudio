-- The Shorts thumbnail of a clip: the offered frames, the chosen look and the written picture.
CREATE TABLE clip_thumbnails (
    clip_id    TEXT PRIMARY KEY REFERENCES clips (id) ON DELETE CASCADE,
    document   TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
