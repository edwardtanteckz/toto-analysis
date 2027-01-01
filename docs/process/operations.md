---
summary: "What to do when a run is missed, a check fails, a verdict is wrong or a page looks old."
---

# Operations

**Up:** [process](README.md) · **Related:** [jobs and schedule](../architecture/jobs-and-schedule.md)

| What happened | What to do |
| --- | --- |
| Tonight's numbers are missing | Usually timing. Look at when the last run started in Actions, and whether the official result page is back. To run it now: mode `daily` |
| No alert after a draw | Look at the Actions runs. The next run catches it up until the day after. To send it now: mode `test-results-alert` |
| A run was skipped | Run the workflow by hand, mode `daily`. It is safe to repeat |
| "Tests failed" | Nothing was published. Often a changed result page: see the failing parser test |
| "is listed but could not be read" | The official page is down or has changed. Open it: if the result is there, save the page as a fixture and fix the parser |
| "Data check failed" | The message names the rule and the draw. Compare it with the official page, then fix the stored draw or the parser |
| "False-alarm check failed" | A test flags fair data too often or too rarely. Run `python -m analysis.calibration --full` before trusting the verdict |
| "A sealed pick does not match its seal" | Nothing was saved. Run `scripts/verify_picks.py` to see which draw, then look at the history of `data/pick_seals.jsonl` and `picks`. Never edit a seal to make it match |
| Timestamp servers not reached | Nothing to do: later runs try again |
| A wrong verdict was recorded | Never edit it. `python -m analysis.verdict correct <id> "<reason>"` adds a dated correction |
| Picks must be replaced | `python -m jobs.make_picks --supersede "<reason>"`, before 6pm on the day of the draw |
| A page looks old | The footer has the build time. Pages change only with new draws, picks or seals. After a design change run `./build_site.sh`, commit `reports/` and push |

## Publishing by hand

Pushing `reports/*.html` or `reports/api/*` to `main` publishes the site after the tests and the seal check. Pull first: the job commits the
same files, and a built page can't be merged by hand. If they conflict, take `main`'s `data/`, then build again.
