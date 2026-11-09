#!/usr/bin/env bash
set -euo pipefail

# Scrape player photos
python -m scraper.player_photos_scraper

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
