#!/usr/bin/env bash
set -euo pipefail

# Recruiting rankings (ESPN) and the NBA mock draft (Tankathon)
python -u -m scraper.recruiting_scraper

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
