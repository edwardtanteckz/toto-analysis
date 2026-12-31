#!/usr/bin/env bash
# One-time local setup (macOS / Linux): .venv with the dependencies, and both services on its import path.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
echo "Using $($PY --version) at $(command -v "$PY")"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt pytest
SITE=$(.venv/bin/python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
printf '%s\n%s\n' "$PWD/services/core" "$PWD/services/web" > "$SITE/toto.pth"   # run again after moving the folder
.venv/bin/python -c "import website.build; from sgpools import db; print('Database:', db.DB_PATH)"
[ -f .env ] || echo "Alerts are off: cp .env.example .env && chmod 600 .env, then fill it in."
echo "Setup complete. Build the site: ./build_site.sh --open"
