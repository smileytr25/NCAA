#!/usr/bin/env bash
set -euo pipefail

# Refresh broadcast listings
args=()
[[ -z "$START_DATE" ]] || args+=(--start-date "$START_DATE")
[[ -z "$END_DATE" ]] || args+=(--end-date "$END_DATE")
[[ -z "$SEASON" ]] || args+=(--season "$SEASON")
[[ "$ALL_STORED" != "true" ]] || args+=(--all-stored)
python -u -m scraper.game_broadcasts_scraper "${args[@]}"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
