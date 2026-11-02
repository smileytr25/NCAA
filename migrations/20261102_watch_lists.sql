CREATE TABLE IF NOT EXISTS watch_lists (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL CHECK (BTRIM(name) <> ''),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_watch_lists_name_lower ON watch_lists (LOWER(name));

CREATE TABLE IF NOT EXISTS watch_list_items (
    id BIGSERIAL PRIMARY KEY,
    watch_list_id BIGINT NOT NULL REFERENCES watch_lists(id) ON DELETE CASCADE,
    season TEXT NOT NULL,
    game_date DATE NOT NULL,
    gameid TEXT NOT NULL,
    away_team TEXT NOT NULL CHECK (BTRIM(away_team) <> ''),
    home_team TEXT NOT NULL CHECK (BTRIM(home_team) <> ''),
    added_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (watch_list_id, game_date, gameid)
);

CREATE INDEX IF NOT EXISTS idx_watch_list_items_list ON watch_list_items (watch_list_id, game_date);
