-- Additive migration. On SQLite the table lives in the attached personal
-- database so jobs survive data-snapshot refreshes and are never published.
CREATE TABLE IF NOT EXISTS game_assessment_jobs (
    job_id TEXT PRIMARY KEY,
    dedupe_key TEXT NOT NULL,
    game_key TEXT NOT NULL,
    gameid TEXT NOT NULL,
    season TEXT NOT NULL,
    game_date DATE NOT NULL,
    away_team TEXT NOT NULL,
    home_team TEXT NOT NULL,
    question TEXT,
    model_name TEXT NOT NULL,
    context_version TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'complete', 'failed', 'cancelled')),
    stage TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    worker_id TEXT,
    heartbeat_at TIMESTAMPTZ,
    context_json JSONB,
    context_sha256 TEXT,
    assessment_json JSONB,
    error_code TEXT,
    error TEXT,
    retryable BOOLEAN,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);
-- At most one queued/running job per game + question + model + contract.
CREATE UNIQUE INDEX IF NOT EXISTS idx_game_assessment_jobs_active
    ON game_assessment_jobs (dedupe_key) WHERE status IN ('queued', 'running');
CREATE INDEX IF NOT EXISTS idx_game_assessment_jobs_queue ON game_assessment_jobs (status, created_at);
CREATE INDEX IF NOT EXISTS idx_game_assessment_jobs_game ON game_assessment_jobs (game_key, created_at);
