#!/usr/bin/env bash
set -euo pipefail

# Scrape KenPom rankings
python -u -m scraper.kenpom_rankings_scraper

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
