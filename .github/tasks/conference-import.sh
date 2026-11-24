#!/usr/bin/env bash
set -euo pipefail

# Import one season's conference membership from static/conferences-<season>.csv.
# --replace makes the season match the CSV exactly (corrected or removed teams drop out).
season="${INPUT_SEASON:?season is required}"
[[ "$season" =~ ^[0-9]{4}-[0-9]{2}$ ]] || { echo "Season must look like 2026-27" >&2; exit 1; }
csv="static/conferences-${season}.csv"
[[ -f "$csv" ]] || { echo "Missing $csv" >&2; exit 1; }
python -u -m scraper.import_conferences "$csv" --season "$season" --replace

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi

# Rebuild the tables that carry each team's conference
python -u -m scraper.refresh_derived

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
