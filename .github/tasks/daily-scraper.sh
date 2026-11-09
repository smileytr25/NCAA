#!/usr/bin/env bash
set -euo pipefail

# Run daily scraper
if [[ -n "$INPUT_START_DATE" || -n "$INPUT_END_DATE" ]]; then
  python -u -m scraper.scraper \
    --start-date "$INPUT_START_DATE" \
    --end-date "$INPUT_END_DATE"
else
  python -u -m scraper.scraper
fi

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi

# Refresh schedule and derived team data
python -u -m scraper.refresh_derived

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi

# Compute adjusted team ratings
python -u -m scraper.team_ratings_scraper

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi

# Refresh NCAA tournament brackets and archived inputs
python -u -m scraper.tournament_scraper --auto

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
