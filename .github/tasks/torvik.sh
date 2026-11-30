#!/usr/bin/env bash
set -euo pipefail

# Barttorvik T-Rank: today's team ratings and this season's players (optionally a time-machine backfill first)
if [[ -n "${BACKFILL_FROM:-}" ]]; then
  python -u -m scraper.torvik_scraper --backfill "$BACKFILL_FROM" --skip-players
fi
args=()
[[ -z "${PLAYERS_SEASON:-}" ]] || args+=(--players-season "$PLAYERS_SEASON")
python -u -m scraper.torvik_scraper "${args[@]}"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
