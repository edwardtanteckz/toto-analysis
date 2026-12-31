"""Run independent analyses side by side, one process each."""
from __future__ import annotations

import logging
import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor

MAX_WORKERS = 4        # what a GitHub runner has; more would only compete for memory
ONE_THREAD = {k: "1" for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}
log = logging.getLogger("parallel")


def _timed(fn, args):
    t = time.perf_counter()
    return fn(*args), time.perf_counter() - t


def run(jobs: dict[str, tuple]) -> dict:
    """jobs: name -> (function, *arguments), longest first. Returns name -> result. An error in one job is raised here.
    TOTO_WORKERS=1 runs them one after another in this process."""
    workers = min(int(os.environ.get("TOTO_WORKERS") or MAX_WORKERS), os.cpu_count() or 1, len(jobs))
    out = {}
    if workers <= 1:
        for name, (fn, *args) in jobs.items():
            out[name], seconds = _timed(fn, args)
            log.info("%s done in %.1fs", name, seconds)
        return out
    # Each process works on one thread, or four processes with four threads each would fight over four cores.
    before = {k: os.environ.get(k) for k in ONE_THREAD}
    os.environ.update({k: v for k, v in ONE_THREAD.items() if before[k] is None})
    try:
        with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
            running = {name: pool.submit(_timed, fn, args) for name, (fn, *args) in jobs.items()}
            for name, job in running.items():
                out[name], seconds = job.result()
                log.info("%s done in %.1fs", name, seconds)
    finally:
        for k, v in before.items():
            if v is None:
                os.environ.pop(k, None)
    return out
