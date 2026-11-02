-- Additive migration: safe to run against the existing database.
CREATE TABLE IF NOT EXISTS game_broadcasts (
    source TEXT NOT NULL,
    source_event_id TEXT NOT NULL,
    season TEXT NOT NULL,
    game_date DATE NOT NULL,
    away_team TEXT NOT NULL CHECK (BTRIM(away_team) <> ''),
    home_team TEXT NOT NULL CHECK (BTRIM(home_team) <> ''),
    scheduled_at TIMESTAMPTZ,
    broadcasts JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_url TEXT,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (source, source_event_id),
    CHECK (jsonb_typeof(broadcasts) = 'array')
);
CREATE INDEX IF NOT EXISTS idx_game_broadcasts_date ON game_broadcasts (game_date);
