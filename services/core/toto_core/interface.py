"""Everything services/web may use from core. The page builders import this module and nothing else from core
(services/web/tests/test_layout.py), so a change behind these names never needs a change in the pages.
"""
from analysis.calibration import LEVELS as FLAW_LEVELS
from analysis.datacheck import MAX_AGE_DAYS
from analysis.deep.run import deep_tests, winner_counts
from analysis.history import SIMS as HISTORY_SIMS
from analysis.picks import TOTO_ODDS
from analysis.run import fairness, problems
from analysis.seals import SALES_CLOSE
from analysis.stats import MC_SIMS, TOTO_49_FIRST_DRAW
from analysis.verdict import (ALPHA, CONFIRM_NEW_DRAWS, GAMES, LABEL, METHOD_CHANGES, METHOD_VERSION, STATES, VERDICT_TESTS,
                              fmt_date, sg_now)
from rl.results import training_results
from toto_core.paths import REPORTS

__all__ = [
    # results
    "fairness", "problems", "deep_tests", "winner_counts", "training_results",
    # the verdict's rules and words
    "ALPHA", "CONFIRM_NEW_DRAWS", "GAMES", "LABEL", "METHOD_CHANGES", "METHOD_VERSION", "STATES", "VERDICT_TESTS", "fmt_date", "sg_now",
    # figures the methods page quotes
    "FLAW_LEVELS", "HISTORY_SIMS", "MAX_AGE_DAYS", "MC_SIMS", "SALES_CLOSE", "TOTO_49_FIRST_DRAW", "TOTO_ODDS",
    # where the site is written
    "REPORTS",
]
