#!/usr/bin/env bash
# Build every page into reports/. Options are passed on: --deep, --open, --sims N, --out DIR, --no-record.
set -euo pipefail
source "$(dirname "$0")/scripts/env.sh"
exec "$PY" -m website.build "$@"
