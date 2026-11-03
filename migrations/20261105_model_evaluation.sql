CREATE TABLE IF NOT EXISTS model_prediction_archive (
    game_date DATE NOT NULL,
    pair_key TEXT NOT NULL,
    gameid TEXT NOT NULL,
    away_team TEXT NOT NULL,
    home_team TEXT NOT NULL,
    model_version TEXT NOT NULL,
    scheduled_at TIMESTAMPTZ NOT NULL,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    prediction_json JSONB NOT NULL,
    PRIMARY KEY (game_date, pair_key)
);
