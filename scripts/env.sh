# Sourced by the run scripts: repository root as the working folder, both services on the import path, and $PY.
# setup.sh also writes the two folders into .venv (toto.pth), so `.venv/bin/python -m ...` works from anywhere.
TOTO_REPO="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
cd "$TOTO_REPO"
export PYTHONPATH="$TOTO_REPO/services/core:$TOTO_REPO/services/web${PYTHONPATH:+:$PYTHONPATH}"
PY="$TOTO_REPO/.venv/bin/python"
[ -x "$PY" ] || PY=python3        # GitHub Actions installs into its own Python
