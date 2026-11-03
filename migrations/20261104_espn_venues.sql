-- Keep designation/order separate from actual home-court advantage.
ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS neutral_site BOOLEAN;
ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS venue_name TEXT;
