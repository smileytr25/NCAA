#!/usr/bin/env bash
set -euo pipefail

# Scrape AP poll
echo "Historical backfill: $INPUT_HISTORICAL_BACKFILL"
if [ "$INPUT_HISTORICAL_BACKFILL" = "true" ]; then
  python -u -m scraper.ap_poll_scraper --all
else
  python -u -m scraper.ap_poll_scraper
fi

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
