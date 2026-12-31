"""Shared page shell for the site: the 10 pages, the header with its sections, and the footer.

Every page is one self-contained HTML file in reports/ (index.html is the Fairness page). The header comes from
static/nav.html, so it is identical on every page; only the current section and page are marked. Pages that show one
game at a time also hold the TOTO / 4D switch (static/games.html, placed by __GAMES__); the game travels between pages in
the URL hash (#toto, #4d).
"""
from __future__ import annotations

import html as _html
import json
import logging
import math
import re
from datetime import datetime
from pathlib import Path

from toto_core.interface import REPORTS

STATIC = Path(__file__).resolve().parent / "static"
log = logging.getLogger("website")
REPO = "https://github.com/edwardtanteckz/toto-analysis"

# key, file, page name, section. A section's first page is where its header link goes.
PAGES = [
    ("home", "index.html", "Fairness monitor", "Fairness"),
    ("verdict", "verdict.html", "Verdict history", "Fairness"),
    ("deep", "deep.html", "Deep tests", "Fairness"),
    ("eda", "eda.html", "Draw explorer", "Draw explorer"),
    ("picks", "picks.html", "Next draw and results", "Picks"),
    ("luck", "luck.html", "Ledger", "Picks"),
    ("rl-results", "rl-results.html", "RL agent: training", "Picks"),
    ("rl-model", "rl-model.html", "RL agent: how it works", "Picks"),
    ("odds", "odds.html", "Odds and return", "Odds"),
    ("methods", "methods.html", "Methods and limits", "Methods"),
]
FILE = {k: f for k, f, *_ in PAGES}
TITLE = {k: n for k, _, n, _ in PAGES}
SECTION = {k: s for k, *_, s in PAGES}


def _link(key: str, text: str, current: str = "") -> str:
    cur = f' aria-current="{current}"' if current else ""
    return f'<a href="{FILE[key]}" data-href="{FILE[key]}"{cur}>{_html.escape(text)}</a>'


def sections(page: str) -> str:
    first: dict[str, str] = {}
    for key, *_, sec in PAGES:
        first.setdefault(sec, key)
    return "\n".join("      " + _link(key, sec, "" if sec != SECTION[page] else "page" if key == page else "true")
                     for sec, key in first.items())


def subnav(page: str) -> str:
    """The pages of this page's section, when it has more than one."""
    keys = [k for k, *_, sec in PAGES if sec == SECTION[page]]
    if len(keys) < 2:
        return ""
    links = "".join(_link(k, TITLE[k], "page" if k == page else "") for k in keys)
    return f'  <nav class="subnav" aria-label="{_html.escape(SECTION[page])}"><div class="subnav-in">{links}</div></nav>\n'


def footer() -> str:
    return (f'<footer class="site-foot"><div class="site-foot-in"><span>Results from Singapore Pools, checked daily. '
            f'Page built __GENERATED__.</span><span class="foot-links"><a href="methods.html#data-files">Data files</a><a href="{REPO}/issues">Report an error</a></span></div></footer>')


def static(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def _clean(o):
    """NaN and infinity become null, floats keep 6 decimals."""
    if isinstance(o, float):
        return None if math.isnan(o) or math.isinf(o) else round(o, 6)
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def payload(data, exact: bool = False) -> str:
    """The data a page's script reads, safe inside a <script> element. exact keeps every decimal."""
    return json.dumps(data if exact else _clean(data), separators=(",", ":"),
                      default=lambda o: o.item()).replace("</", "<\\/")          # .item(): numpy scalars that slipped through


def render(template: str, page: str, data_json: str, page_js: str, extra: dict[str, str] | None = None) -> str:
    """Fill a page template: shared CSS, header, footer, game switch, chart library, nav script, page script and data."""
    nav = static("nav.html").replace("__SECTIONS__", sections(page)).replace("__SUBNAV__", subnav(page))
    html = (template.replace("__NAV__", nav).replace("__FOOTER__", footer())
                    .replace("__GAMES__", static("games.html").rstrip())
                    .replace("__TITLE__", _html.escape(TITLE[page]))
                    .replace("__BASE_CSS__", static("base.css"))
                    .replace("__CHARTS_JS__", static("charts.js"))
                    .replace("__NAV_JS__", static("nav.js"))
                    .replace("__PAGE__", page)
                    .replace("__GENERATED__", datetime.now().strftime("%d %b %Y %H:%M")))
    for k, v in (extra or {}).items():
        html = html.replace(k, v)
    # last, so nothing inside the page script or data is treated as a placeholder
    return html.replace("__PAGE_JS__", page_js).replace("__DATA__", data_json)


_SECTION = re.compile(r'[ \t]*(?:<!--[^\n]*-->\s*)?<section class="grid[^"]*" data-panel="(\w+)/([\w-]+)".*?</section>\n', re.S)
_BLOCK = re.compile(r'[ \t]*<!--only:([\w-]+)-->\n(.*?)[ \t]*<!--/only-->\n', re.S)


def only_page(template: str, page: str) -> str:
    """Drop the sections and the <!--only:page--> blocks (page heads, filter) that belong to other pages."""
    t = _BLOCK.sub(lambda m: m.group(2) if m.group(1) == page else "", template)
    return _SECTION.sub(lambda m: m.group(0) if m.group(2) == page else "", t)


def embedded_data(page: str, out_dir: Path = REPORTS) -> str | None:
    """The data already inside a built page, so its look can be rebuilt without running its analysis again."""
    path = out_dir / FILE[page]
    if not path.exists():
        return None
    m = re.search(r"^const (?:DATA|DEEP|RL) = (.*);$", path.read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else None


def write(page: str, html: str, out_dir: Path = REPORTS) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / FILE[page]
    out.write_text(html, encoding="utf-8")
    log.info("wrote %s (%.0f KB)", out, out.stat().st_size / 1024)
    return out
