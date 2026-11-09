#!/usr/bin/env bash
set -euo pipefail

# Import season schedule
args=(--season "$INPUT_SEASON")
if [ -n "$INPUT_START_DATE" ]; then args+=(--start-date "$INPUT_START_DATE"); fi
if [ -n "$INPUT_END_DATE" ]; then args+=(--end-date "$INPUT_END_DATE"); fi
python -u -m scraper.schedule_scraper "${args[@]}"

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
