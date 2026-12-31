#!/usr/bin/env bash
# Fill an empty database: every TOTO 6/49 draw (Oct 2014 on) and every 4D draw since 2000. About 1.5 hours at one
# request a second. Safe to stop and start again: it only fetches what is missing.
set -euo pipefail
source "$(dirname "$0")/env.sh"
"$PY" -m jobs.update_db --toto-history --fourd-history
"$PY" -m jobs.make_picks --show
"$PY" -m website.build --deep
