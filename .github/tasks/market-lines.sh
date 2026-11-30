#!/usr/bin/env bash
set -euo pipefail

# Betting lines (CollegeBasketballData, The Odds API) and title futures (Kalshi, The Odds API), each within its
# free plan's budget (see scraper/market_lines_scraper.py). A season backfill runs only when asked for.
if [[ -n "${CBBD_SEASON:-}" ]]; then
  python -u -m scraper.market_lines_scraper cbbd --season "$CBBD_SEASON"
fi
python -u -m scraper.market_lines_scraper all

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
