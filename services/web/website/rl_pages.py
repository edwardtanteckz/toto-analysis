"""The RL agent pages: rl-results.html (training results) and rl-model.html (how the model works).

The training logs are not in the repository. Without them the pages are rebuilt around the results already in rl-results.html.
"""
from __future__ import annotations

import json
from pathlib import Path

from toto_core import interface as core
from website import shell

PAGES = ("rl-results", "rl-model")
CHART_DATA = ("series", "events")       # only the results page draws the training curves


def build(out_dir: Path = core.REPORTS) -> list[Path]:
    games = core.training_results() or json.loads(shell.embedded_data("rl-results") or "{}")
    if not games:
        raise SystemExit("No training logs in data/rl/ and no built page to reuse: run `python -m rl.train` first.")
    data = {"rl-results": games,
            "rl-model": {g: {k: v for k, v in run.items() if k not in CHART_DATA} for g, run in games.items()}}
    template, js = shell.static("rl_template.html"), shell.static("rl.js")
    return [shell.write(page, shell.render(shell.only_page(template, page), page, shell.payload(data[page], exact=True), js), out_dir)
            for page in PAGES]
