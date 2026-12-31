"""Where things are. Code lives in services/; what the jobs read and write lives in ROOT.

ROOT is the repository, or the folder in TOTO_HOME (a copy with data/, models/ and reports/) to try something out
without touching the real files.
"""
from __future__ import annotations

import os
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]   # services/core
REPO = CORE.parents[1]
ROOT = Path(os.environ.get("TOTO_HOME") or REPO).resolve()
DATA = ROOT / "data"
MODELS = ROOT / "models"
REPORTS = ROOT / "reports"
