-- What the job runner needs on top of the first jobs/clips tables, and the app-wide settings.
ALTER TABLE jobs ADD COLUMN step TEXT;
ALTER TABLE jobs ADD COLUMN download_mode TEXT NOT NULL DEFAULT 'sections';
ALTER TABLE jobs ADD COLUMN keep_downloads INTEGER NOT NULL DEFAULT 0;
ALTER TABLE clips ADD COLUMN step TEXT;

-- Settings of the whole app (not of one video), one row per setting.
CREATE TABLE app_settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
