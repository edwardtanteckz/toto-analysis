"""Shared test setup: make the repo root importable and give tests the saved result pages."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(ROOT))


@pytest.fixture
def page():
    """Read a saved result page from tests/fixtures (real Singapore Pools pages, fetched 31 Dec 2026)."""
    return lambda name: (FIXTURES / name).read_text(encoding="utf-8")
