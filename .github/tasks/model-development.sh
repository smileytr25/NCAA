#!/usr/bin/env bash
set -euo pipefail

# Train models
python -m modeling.model_development

if [[ -f "${GITHUB_ENV:-}" ]]; then set -a; source "$GITHUB_ENV"; set +a; fi
