"""Shared page shell for the report: the 9 pages, the top navbar and the left rail.

Every page is one self-contained HTML file in reports/ (index.html is Picks & Results). The navbar and rail
come from web/nav.html, so they are identical on every page; only the current page's rail tab is marked.
The game (TOTO / 4D) travels between pages in the URL hash (#toto, #4d).
"""
from __future__ import annotations

import html as _html
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
REPORTS = ROOT / "reports"

# key, file, rail name, rail subtitle, rail group
PAGES = [
    ("picks", "index.html", "Picks & Results", "Next draw and the latest result", "Analyzer"),
    ("luck", "luck.html", "Pick analysis", "How well the picks have done", "Analyzer"),
    ("odds", "odds.html", "Odds and return", "Odds per prize and average loss", "Analyzer"),
    ("eda", "eda.html", "EDA", "Are the draws random?", "Analyzer"),
    ("deep", "deep.html", "Deep tests", "NIST, ML, betting agents, Chinese calendar", "Analyzer"),
    ("verdict", "verdict.html", "Verdict", "The tests that count and past verdicts", "Fairness"),
    ("methods", "methods.html", "Methods and limits", "How the verdict is decided", "Fairness"),
    ("rl-results", "rl-results.html", "Training results", "Fine-tuning curves and the test verdict", "Deep RL agent"),
    ("rl-model", "rl-model.html", "How the model works", "State, network, reward, PPO, PBT", "Deep RL agent"),
]
FILE = {k: f for k, f, *_ in PAGES}
TITLE = {k: n for k, _, n, *_ in PAGES}


def rail(current: str) -> str:
    out, group = [], None
    for key, file, name, sub, grp in PAGES:
        if grp != group:
            out.append(f'    <div class="side-group">{_html.escape(grp)}</div>')
            group = grp
        cur = ' aria-current="page"' if key == current else ""
        out.append(f'    <a class="stab" href="{file}" data-href="{file}" data-page="{key}"{cur}>'
                   f'<span class="stab-name">{_html.escape(name)}</span><span class="stab-sub">{_html.escape(sub)}</span></a>')
    return "\n".join(out)


def render(template: str, page: str, data_json: str, page_js: str, extra: dict[str, str] | None = None) -> str:
    """Fill a page template: shared CSS, navbar + rail, chart library, nav script, page script and data."""
    nav = (WEB / "nav.html").read_text(encoding="utf-8").replace("__RAIL__", rail(page))
    html = (template.replace("__NAV__", nav)
                    .replace("__TITLE__", _html.escape(TITLE[page]))
                    .replace("__BASE_CSS__", (WEB / "base.css").read_text(encoding="utf-8"))
                    .replace("__CHARTS_JS__", (WEB / "charts.js").read_text(encoding="utf-8"))
                    .replace("__NAV_JS__", (WEB / "nav.js").read_text(encoding="utf-8"))
                    .replace("__PAGE__", page)
                    .replace("__GENERATED__", datetime.now().strftime("%d %b %Y %H:%M")))
    for k, v in (extra or {}).items():
        html = html.replace(k, v)
    # last, so nothing inside the page script or data is treated as a placeholder
    return html.replace("__PAGE_JS__", page_js).replace("__DATA__", data_json)


_SECTION = re.compile(r'[ \t]*(?:<!--[^\n]*-->\s*)?<section class="grid[^"]*" data-panel="(\w+)/([\w-]+)".*?</section>\n', re.S)
_FILTER = re.compile(r'[ \t]*<div class="filter-bar" id="eda-filter".*?\n  </div>\n', re.S)


def only_page(template: str, page: str) -> str:
    """Drop the sections (and the EDA filter) that belong to other pages."""
    t = _SECTION.sub(lambda m: m.group(0) if m.group(2) == page else "", template)
    return t if page == "eda" else _FILTER.sub("", t)


def write(page: str, html: str, out_dir: Path = REPORTS) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / FILE[page]
    out.write_text(html, encoding="utf-8")
    return out
