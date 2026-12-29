#!/usr/bin/env python3
"""The same test files several times over, for the ones that pass only sometimes (#6213): run in CI's container on one
core by container.py, which reads what this prints.

  rounds.py ROUNDS JOBS LIMIT FILE…

A file's next round goes last in the queue, so that when LIMIT seconds have gone each has had about as many, and it never
runs beside itself, which CI doesn't do either: two of one could want the same port. A
file that hung (tests.py's TIMEOUT) isn't run again: four more would take the time of all the others. The last line is
JSON: {file: {"ran": n, "failed": n, "seconds": the longest, "output": the first failure's, "skipped": the most tests it
skipped by itself in a round, "reasons": why}}.
"""
import concurrent.futures
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402
import tests  # noqa: E402
from shares import ALONE, HEAVY  # noqa: E402


def run(root, files, rounds, jobs, limit, say=lambda line: print(line, file=sys.stderr, flush=True)):
    """{file: what came of it}, as above. The heavy ones, and those that measure time, one by one after the rest,
    much as tests.run has them (#5667, #6215)."""
    deadline = time.monotonic() + limit
    heavy = [f for f in files if f.endswith(HEAVY)] + [f for f in files if f in ALONE]
    found = run_part(root, [f for f in files if f not in heavy], rounds, jobs, deadline, say)
    return {**found, **run_part(root, heavy, rounds, 1, deadline, say)}


def run_part(root, files, rounds, jobs, deadline, say):
    found = {f: {"ran": 0, "failed": 0, "seconds": 0, "output": "", "skipped": 0, "reasons": []} for f in files}
    over = False
    with tests.ended_with_us() as running, concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        def begin(f):
            return pool.submit(tests.run_one, root, f, running)
        left = {begin(f) for f in files}
        while left:
            done, left = concurrent.futures.wait(left, None if over else max(0, deadline - time.monotonic()),
                                                 concurrent.futures.FIRST_COMPLETED)
            for result in done:
                f, ok, seconds, summary, _, out = result.result()
                if over and not ok:     # ended by us, or never begun
                    continue
                got = found[f]
                got["ran"] += 1
                got["seconds"] = round(max(got["seconds"], seconds), 1)
                skipped, reasons = tests.skips(out)
                got["skipped"] = max(got["skipped"], skipped)
                got["reasons"] = sorted({*got["reasons"], *reasons})
                if not ok:
                    got["failed"] += 1
                    got["output"] = got["output"] or tests.telling(out, 40)
                say(f"round {got['ran']}: {'ok  ' if ok else 'FAIL'} {f} ({summary}, {seconds:.1f} s)")
                hung = not ok and out.endswith(f"timed out after {tests.limit_of(f)} s")
                if got["ran"] < rounds and not hung and not over:
                    left.add(begin(f))
            if left and not over and time.monotonic() >= deadline:
                over = True
                running.stop()
    return found


def main():
    rounds, jobs, limit = map(int, sys.argv[1:4])
    try:
        guard.check(tests.ROOT)
    except guard.Refused as e:
        sys.exit(f"no test was run: {e} (.github/ci/guard.py)")
    print(json.dumps(run(tests.ROOT, sys.argv[4:], rounds, jobs, limit)))


if __name__ == "__main__":
    main()
