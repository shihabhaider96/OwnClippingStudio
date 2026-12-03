-- The clip settings chosen in the Clip Settings step, so a page reload or restart keeps them.
-- `id` is fixed to 1: there is only one set of settings for the current source.
CREATE TABLE clip_settings_session (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    settings    TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
