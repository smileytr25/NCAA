#!/usr/bin/env bash
set -euo pipefail

# Compute team ratings
python -u -m scraper.team_ratings_scraper

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
