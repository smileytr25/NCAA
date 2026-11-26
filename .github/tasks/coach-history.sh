#!/usr/bin/env bash
set -euo pipefail

# Import school and coach NCAA tournament history (missing seasons plus the last two)
args=()
if [ "${COACH_HISTORY_REFRESH:-false}" = "true" ]; then args+=(--refresh); fi
python -u -m scraper.coach_history_scraper "${args[@]}"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
