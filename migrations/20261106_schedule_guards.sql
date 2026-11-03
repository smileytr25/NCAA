CREATE TABLE IF NOT EXISTS schedule_exclusions (
    game_date DATE NOT NULL,
    gameid TEXT NOT NULL,
    away_team TEXT NOT NULL,
    home_team TEXT NOT NULL,
    reason TEXT NOT NULL CHECK (reason IN ('exhibition','superseded','cancelled','postponed')),
    source_url TEXT NOT NULL,
    details TEXT NOT NULL,
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (game_date, gameid)
);

CREATE OR REPLACE FUNCTION schedule_pair_key(a TEXT, b TEXT) RETURNS TEXT
LANGUAGE SQL IMMUTABLE STRICT PARALLEL SAFE AS $$
    SELECT LEAST(regexp_replace(lower(a), '[^a-z0-9]', '', 'g'), regexp_replace(lower(b), '[^a-z0-9]', '', 'g'))
        || '|' || GREATEST(regexp_replace(lower(a), '[^a-z0-9]', '', 'g'), regexp_replace(lower(b), '[^a-z0-9]', '', 'g'))
$$;

CREATE OR REPLACE VIEW display_schedule AS
    SELECT s.* FROM schedule s WHERE NOT EXISTS (
        SELECT 1 FROM schedule_exclusions x WHERE x.active AND x.game_date=s.date
        AND (x.gameid=s.gameid OR
             (x.away_team=s.team AND x.home_team=s.opponent) OR
             (x.away_team=s.opponent AND x.home_team=s.team))
    );

CREATE OR REPLACE VIEW display_games AS
    SELECT g.* FROM games g WHERE NOT EXISTS (
        SELECT 1 FROM schedule_exclusions x WHERE x.active AND x.game_date=g.date
        AND (x.gameid=g.gameid OR
             (x.away_team=g.away_team AND x.home_team=g.home_team) OR
             (x.away_team=g.home_team AND x.home_team=g.away_team))
    );

CREATE OR REPLACE VIEW display_broadcasts AS
    SELECT b.* FROM game_broadcasts b WHERE NOT EXISTS (
        SELECT 1 FROM schedule_exclusions x WHERE x.active AND x.game_date=b.game_date
        AND ((x.away_team=b.away_team AND x.home_team=b.home_team) OR
             (x.away_team=b.home_team AND x.home_team=b.away_team))
    );
