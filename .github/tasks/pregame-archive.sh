#!/usr/bin/env bash
set -euo pipefail

# Select Arizona game date
python - <<'PY'
import os
from datetime import date
from utility.util import arizona_today, get_season
target = date.fromisoformat(os.environ['REQUESTED_DATE']) if os.environ.get('REQUESTED_DATE') else arizona_today()
with open(os.environ['GITHUB_ENV'], 'a') as output:
    output.write(f'GAME_DATE={target.isoformat()}\nGAME_SEASON={get_season(target)}\n')
PY

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi

# Refresh today's schedule
python -u -m scraper.schedule_scraper --season "$GAME_SEASON" --start-date "$GAME_DATE" --end-date "$GAME_DATE"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi

# Refresh today's tipoff times and venues
python -u -m scraper.game_broadcasts_scraper --start-date "$GAME_DATE" --end-date "$GAME_DATE"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi

# Archive every scheduled game and verify coverage
for attempt in 1 2 3; do
  if python -u -m utility.pregame_worker --date "$GAME_DATE" --all-games --strict --allow-missed-deadlines; then
    exit 0
  fi
  if [[ "$attempt" -lt 3 ]]; then
    echo "Archive attempt $attempt incomplete; retrying missing games in 60 seconds."
    sleep 60
  fi
done
exit 1

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
