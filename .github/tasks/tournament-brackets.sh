#!/usr/bin/env bash
set -euo pipefail

# Import tournament and historical NET snapshot
python -u -m scraper.tournament_scraper --season "$TOURNAMENT_SEASON"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
