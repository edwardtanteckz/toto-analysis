"""The deep tests page (deep.html): harder looks at the draws, and TOTO winner counts. Exploratory, apart from the verdict."""
from __future__ import annotations

import json
from pathlib import Path

from toto_core import interface as core
from website import shell

PAGE = "deep"


def _write(data: dict, out_dir: Path) -> list[Path]:
    return [shell.write(PAGE, shell.render(shell.static("deep_template.html"), PAGE, shell.payload(data), shell.static("deep.js")), out_dir)]


def build(out_dir: Path = core.REPORTS, quick: bool = False) -> list[Path]:
    """Run the tests and write the page."""
    return _write(core.deep_tests(quick), out_dir)


def behind(newest: dict[str, str | None], out_dir: Path = core.REPORTS) -> bool:
    """Whether the results in the page miss a stored draw. newest: game -> date of its last draw."""
    stored = json.loads(shell.embedded_data(PAGE, out_dir) or "{}")
    return any(stored.get(g, {}).get("last_date") != day for g, day in newest.items())


def restyle(out_dir: Path = core.REPORTS) -> list[Path]:
    """Rebuild the page around the test results already in it. Only the winner counts, which take seconds, are worked out again."""
    stored = shell.embedded_data(PAGE)
    if not stored:
        raise SystemExit("There is no built deep tests page yet: run `python -m website.build --deep`.")
    data = json.loads(stored)
    data["toto"]["winners"] = core.winner_counts()
    return _write(data, out_dir)
