-- ESPN finals are presentation-only fallbacks, separate from canonical games.
ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS is_final BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS away_points INTEGER CHECK (away_points >= 0);
ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS home_points INTEGER CHECK (home_points >= 0);
