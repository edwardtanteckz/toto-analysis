#!/usr/bin/env bash
# Show the built site at http://127.0.0.1:8070 (or the port given). Ctrl-C stops it.
set -euo pipefail
source "$(dirname "$0")/scripts/env.sh"
PORT="${1:-8070}"
echo "http://127.0.0.1:$PORT"
exec "$PY" -m http.server "$PORT" --bind 127.0.0.1 --directory reports
