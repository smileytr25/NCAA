#!/usr/bin/env bash
set -euo pipefail

# Scrape logos
python -m scraper.logos_scraper

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
