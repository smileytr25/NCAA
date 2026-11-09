#!/usr/bin/env bash
set -euo pipefail

# Scrape season rosters
args=(--season "$ROSTER_SEASON")
if [ -n "$ROSTER_TEAM" ]; then args+=(--team "$ROSTER_TEAM"); fi
python -u -m scraper.roster_scraper "${args[@]}"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
