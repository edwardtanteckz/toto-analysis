"""The built site: every page is there, nothing is left unfilled, and every link inside the site works."""
from __future__ import annotations

import re

import pytest

from toto_core import interface as core
from website import feeds, shell, trust

PAGES = [p[0] for p in shell.PAGES]


@pytest.fixture(scope="module")
def site():
    return {k: (shell.REPORTS / shell.FILE[k]).read_text(encoding="utf-8") for k in PAGES}


def body(html):
    """The page without its scripts and styles."""
    return re.sub(r"<(script|style)\b.*?</\1>", "", html, flags=re.S)


@pytest.mark.parametrize("page", PAGES)
def test_page_is_complete(site, page):
    html = body(site[page])
    assert not re.findall(r"__[A-Z_]+__", html)
    assert len(re.findall(r"<h1\b", html)) == 1
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})
    assert not re.search(r'<(?:script|img|link|iframe)[^>]+(?:src|href)="https?:', site[page])  # self-contained


@pytest.mark.parametrize("page", PAGES)
def test_links_inside_the_site_work(site, page):
    by_file = {shell.FILE[k]: body(h) for k, h in site.items()}
    views = {"toto", "4d"}                                   # hashes the pages read as "open this game"
    for href in re.findall(r'href="([^"]+)"', body(site[page])):
        if href.startswith(("http", "mailto:")):
            continue
        file, _, anchor = href.partition("#")
        if file.startswith(feeds.FOLDER + "/"):             # a data file, not a page
            assert (shell.REPORTS / file).is_file(), href
            continue
        target = by_file[file or shell.FILE[page]]
        assert not anchor or anchor.split("/")[0] in views or f'id="{anchor}"' in target, href


def rec(state, game):
    return {"state": state, "tests": [], "game": game}


@pytest.mark.parametrize("toto,fourd,words", [
    ("no_evidence", "no_evidence", "No evidence of bias in either game"),
    ("watch", "no_evidence", "Unusual result in TOTO, waiting to repeat"),
    ("watch", "evidence", "Evidence of bias in 4D"),
    ("evidence", "evidence", "Evidence of bias in TOTO and 4D"),
    ("no_evidence", "not_updated", "4D not updated: data check failed"),
])
def test_headline(toto, fourd, words):
    assert trust.headline({"toto": rec(toto, "toto"), "fourd": rec(fourd, "fourd")}) == words


def test_bars_cross_the_line_only_when_flagged():
    """On its own, a test is flagged when its p is below 0.05 / (2 x tests in its game): the dashed line."""
    for tests in core.VERDICT_TESTS.values():
        limit = core.ALPHA / (2 * len(tests))
        line = trust.bar_height(limit)
        assert trust.bar_height(limit * 1.5) < line < trust.bar_height(limit / 1.5)
    assert trust.bar_height(1.0) == 2 and trust.bar_height(0.0) == trust.BAR_PX
