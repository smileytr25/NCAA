#!/usr/bin/env bash
set -euo pipefail

# Officials, fouls and free throws for newly finished games (ESPN), then refit the officials' ratings
python -u -m scraper.officials_scraper --max-games "${MAX_GAMES:-400}"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
