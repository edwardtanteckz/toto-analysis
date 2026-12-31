#!/usr/bin/env bash
# The daily job, as GitHub Actions runs it: new results, picks and seals, pages, results alert.
# Run it here only to test: it sends a real alert when a new draw has not been alerted yet and .env holds a bot token.
set -euo pipefail
source "$(dirname "$0")/scripts/env.sh"
exec "$PY" scripts/daily_job.py
