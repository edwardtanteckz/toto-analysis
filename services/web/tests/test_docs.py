"""The documentation: every doc has a summary, is listed in its folder's index, and links to files that exist."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
DOCS = REPO / "docs"
ALL = sorted(DOCS.rglob("*.md"))
LINKED = ALL + [REPO / "README.md", REPO / "CLAUDE.md", REPO / "services/core/CLAUDE.md", REPO / "services/web/CLAUDE.md"]
name = lambda p: str(p.relative_to(REPO))  # noqa: E731


@pytest.mark.parametrize("path", ALL, ids=name)
def test_summary_and_index(path):
    text = path.read_text(encoding="utf-8")
    assert re.match(r'---\nsummary: "[^"\n]+"\n---\n\n# ', text)
    if path != DOCS / "README.md":
        assert "\n**Up:** [" in text
        index = path.parent.parent / "README.md" if path.name == "README.md" else path.parent / "README.md"
        target = path.relative_to(index.parent).as_posix()
        listed = index.read_text(encoding="utf-8")
        assert f"]({target})" in listed or path.parent == DOCS / "modules", f"{index} does not list {target}"


@pytest.mark.parametrize("path", LINKED, ids=name)
def test_links_lead_somewhere(path):
    for href in re.findall(r"\]\(([^)\s]+)\)", path.read_text(encoding="utf-8")):
        if not href.startswith(("http", "#")):
            assert (path.parent / href.split("#")[0]).exists(), href
