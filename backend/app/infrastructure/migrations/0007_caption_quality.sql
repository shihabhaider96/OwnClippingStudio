-- Which speech model writes the captions; captions made before the choice existed used the fast one.
ALTER TABLE caption_session ADD COLUMN quality TEXT NOT NULL DEFAULT 'fast';
