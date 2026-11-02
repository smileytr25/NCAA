-- Additive migration for live ESPN score/status updates.
ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS status_state TEXT;
ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS status_name TEXT;
ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS status_period INTEGER;
ALTER TABLE game_broadcasts ADD COLUMN IF NOT EXISTS status_display_clock TEXT;
