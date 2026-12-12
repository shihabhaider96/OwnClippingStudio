-- "Find moments": the finished result of a search is kept per video, speech model and language, so
-- the same video gives the same moments every time. `version` is the version of the prompts that
-- made it; a result of older prompts is not reused.
CREATE TABLE moment_results (
    video      TEXT NOT NULL,
    quality    TEXT NOT NULL,
    language   TEXT NOT NULL,
    version    INTEGER NOT NULL,
    work       TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (video, quality, language)
);
