"""The analyzer pages: picks.html (next draw and results), luck.html (picks ledger) and eda.html (draw explorer).

They share static/template.html and static/app.js; each page keeps only its own sections and gets only the data it shows.
"""
from __future__ import annotations

from pathlib import Path

from website import shell

PAGES = ("picks", "luck", "eda")
RECENT = 15            # draws in the "recent draws" table of the picks page


def data(res: dict, page: str) -> dict:
    """res: the results of core.fairness()."""
    rows, today = res["rows"], res["today"]
    if page != "eda":                       # the draw explorer alone needs the full history and the tests
        rows = {g: r[-RECENT:] if page == "picks" else [] for g, r in rows.items()}
    out = {
        "scope": {"year": today.year, "month": today.month, "min_draws": res["min_draws"]},
        "toto": {"draws": rows["toto"]}, "fourd": {"draws": rows["fourd"]}, "mc_sims": res["sims"], "picks": res["picks"],
        "returns": {"toto": res["odds"]["toto_return"], "fourd": res["odds"]["big_return"]},  # average paid back per $1 (4D: Big bet)
    }
    if page == "eda":
        out["toto"]["scopes"] = res["scopes"]["toto"]
        out["fourd"] |= res["fourd_by_time"] | {"scopes": res["scopes"]["fourd"]}
    return out


def build(res: dict, out_dir: Path) -> list[Path]:
    template, js = shell.static("template.html"), shell.static("seals.js") + shell.static("app.js")
    return [shell.write(page, shell.render(shell.only_page(template, page), page, shell.payload(data(res, page)), js), out_dir)
            for page in PAGES]
