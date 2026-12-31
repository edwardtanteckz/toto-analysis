"""Shared test setup: give tests the saved result pages."""
from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def page():
    """Read a saved result page from fixtures/ (real Singapore Pools pages, fetched 31 Dec 2026)."""
    return lambda name: (FIXTURES / name).read_text(encoding="utf-8")
