-- The intro/outro style: the current choice (one row, tied to a video) and the style of each job.
CREATE TABLE style_session (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    source_id   TEXT NOT NULL,
    style       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
-- NULL (jobs made before styles existed) means "no style".
ALTER TABLE jobs ADD COLUMN style TEXT;
