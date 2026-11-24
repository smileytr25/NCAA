#!/usr/bin/env bash
set -euo pipefail

# Backfill this season's play-by-play aggregates and ESPN lines
args=(--max-games "${MAX_GAMES:-1500}" --per-minute "${PER_MINUTE:-30}")
[[ -z "${START_DATE:-}" ]] || args+=(--start-date "$START_DATE")
[[ -z "${END_DATE:-}" ]] || args+=(--end-date "$END_DATE")
season=$(python -c 'from utility.util import arizona_today, get_season; print(get_season(arizona_today()))')
python -u -m scraper.pbp_backfill --season "$season" "${args[@]}"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
