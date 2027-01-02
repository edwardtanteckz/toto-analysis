"""Build the site into reports/.

    python -m website.build            # every page (about 20 s); the deep tests page keeps its last results
    python -m website.build --deep     # also run the deep tests again (about a minute more)
    python -m website.build --sims 300 --out /tmp/preview --no-record    # a quick preview that changes nothing
"""
from __future__ import annotations

import argparse
import json
import logging
import webbrowser
from pathlib import Path

from toto_core import interface as core
from website import analyzer, deep, feeds, rl_pages, shell, trust

DAILY_PAGES = analyzer.PAGES + trust.PAGES      # rebuilt whenever there are new draws, picks or seals


def daily_pages(out_dir: Path = core.REPORTS, sims: int = core.MC_SIMS, record: bool = True) -> dict:
    """Run the analysis, write the pages and data files that change with it, and return the results."""
    res = core.fairness(sims, record)
    analyzer.build(res, out_dir)
    trust.build(res, out_dir)
    feeds.build(res["verdict"], res["picks"], out_dir)
    return res


def missing(pages) -> bool:
    return not all((core.REPORTS / shell.FILE[p]).exists() for p in pages)


def behind(newest: dict[str, str | None], folder: Path = core.REPORTS) -> bool:
    """Whether the built pages miss a stored draw, as after a page build that failed. newest: game -> date of its last draw."""
    path = folder / feeds.FOLDER / "latest-draws.json"
    if not path.exists():
        return True
    built = json.loads(path.read_text(encoding="utf-8"))["data_to"]
    return any(built[g]["draw_date"] != day for g, day in newest.items())


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--deep", action="store_true", help="run the deep tests again")
    p.add_argument("--quick", action="store_true", help="with --deep: fewer simulations, for a preview")
    p.add_argument("--sims", type=int, default=core.MC_SIMS, help="simulations per analysis (default 10000)")
    p.add_argument("--out", type=Path, default=core.REPORTS, help="output folder (default reports/)")
    p.add_argument("--no-record", action="store_true", help="leave the verdict history, calibration and test history untouched")
    p.add_argument("--open", action="store_true", help="open the site in the browser")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    daily_pages(args.out, args.sims, not args.no_record)
    deep.build(args.out, args.quick) if args.deep else deep.restyle(args.out)
    rl_pages.build(args.out)
    if args.open:
        webbrowser.open((args.out / "index.html").resolve().as_uri())


if __name__ == "__main__":
    main()
