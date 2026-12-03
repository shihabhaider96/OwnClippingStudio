-- The single source (video) chosen in the Source step, so a page reload or restart keeps it.
-- `id` is fixed to 1: there is only ever one current source.
CREATE TABLE source_session (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    source      TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
