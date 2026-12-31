---
summary: "Index of the core (backend) module docs."
---

# Core modules

**Up:** [modules](../README.md) · Code: `services/core` · Rules for changing it: [services/core/CLAUDE.md](../../../services/core/CLAUDE.md)

| Doc | Covers | Code |
| --- | --- | --- |
| [data-pipeline.md](data-pipeline.md) | Fetching results, first load, data checks | `sgpools/`, `jobs/update_db.py`, `analysis/datacheck.py` |
| [picks-and-seals.md](picks-and-seals.md) | When picks are made, sealed, stamped and checked | `analysis/picks.py`, `analysis/seals.py`, `jobs/make_picks.py` |
| [results-alert.md](results-alert.md) | The message after each draw | `jobs/results_alert.py`, `sgpools/notify.py` |

What the numbers mean: [methods/](../../methods/README.md). When it all runs: [jobs and schedule](../../architecture/jobs-and-schedule.md).
