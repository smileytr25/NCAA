#!/usr/bin/env bash
set -euo pipefail

# Scrape NET rankings
python -m scraper.net_rankings_scraper

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
