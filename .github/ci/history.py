#!/usr/bin/env python3
"""How often each test fails in CI, and whether the same code passed elsewhere: which are unsteady, and which broke (#6211).

  history.py [--runs N] [--branch NAME] [--json]

Reads the logs of the branch's last N finished runs with gh, every attempt of each, and lists the tests that failed in any:

  failed     first tries that failed, of all its first tries, and the share
  same code  how many of those failures the same commit also passed: the second try in the run, or another attempt or run
             of it. One is enough to call it unsteady
  same test  how many of the rest passed in the nearest run before or after with its own file unchanged. A hint only: the
             code it tests may have changed in between, so a real fault that was fixed looks like this too

A run where more than COMMON files failed had one cause for them all (an environment, a missing package): it is named on
a line of its own, and its results are left out, as they say nothing of the tests.

An unsteady test becomes a bug, read as a possible fault in the product first: 11 of the first 30 or so were (#6183).
What a finished attempt's log said never changes, so it is kept in ~/.cache/nightdrive/ci-history."""
import argparse
import collections
import concurrent.futures
import io
import json
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "nightdrive", "ci-history")
RESULT = re.compile(r"test: (again )?(ok  |FAIL) (\S+_test\.py) \(.*, [\d.]+ s\)\s*$")

COMMON = 10
AT_ONCE = 6      # logs fetched side by side: each is a few seconds' wait for GitHub

# One attempt of a run: sha, first and second {file: passed}
Attempt = collections.namedtuple("Attempt", "run number sha date first second")


def gh(*args):
    """gh api's answer as bytes, None when GitHub no longer has it (logs are kept 90 days)"""
    r = subprocess.run(["gh", "api", *args], cwd=ROOT, capture_output=True)
    if r.returncode:
        err = r.stderr.decode(errors="replace").strip()
        if "HTTP 404" in err or "HTTP 410" in err:
            return None
        sys.exit(f"history.py: gh: {err}")
    return r.stdout


def results(lines):
    """({file: passed} of the first tries, the same of the second) from a log's lines"""
    first, second = {}, {}
    for m in filter(None, map(RESULT.search, lines)):
        (second if m[1] else first)[m[3]] = m[2] != "FAIL"
    return first, second


def unzip(data):
    """The lines of each job's log in the attempt's zip; the folders beside them have the same again, step by step"""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if "/" not in name:
                yield from z.read(name).decode(errors="replace").splitlines()


def attempt(run, number):
    path = os.path.join(CACHE, f"{run['id']}-{number}.json")
    try:
        with open(path) as fh:
            first, second = json.load(fh)
    except (OSError, ValueError):
        # Escapes: without the flag gh refuses a log that has any (#6183)
        data = gh("--allow-escape-sequences", f"repos/{{owner}}/{{repo}}/actions/runs/{run['id']}/attempts/{number}/logs")
        if data is None:
            print(f"history.py: run {run['id']}, attempt {number}: its log is gone", file=sys.stderr)
            return None
        first, second = results(unzip(data))
        os.makedirs(CACHE, exist_ok=True)
        with open(path + ".new", "w") as fh:
            json.dump([first, second], fh)
        os.replace(path + ".new", path)
    return Attempt(run["id"], number, run["head_sha"], run["created_at"], first, second)


def attempts(branch, n):
    """The last n finished runs' attempts, the oldest first"""
    runs, page = [], 1
    while len(runs) < n:
        got = json.loads(gh(f"repos/{{owner}}/{{repo}}/actions/workflows/ci.yml/runs?branch={branch}&status=completed"
                            f"&per_page=100&page={page}") or b"{}").get("workflow_runs", [])
        runs += [r for r in got if r["conclusion"] in ("success", "failure")]
        page += 1
        if not got:
            break
    runs = sorted(runs[:n], key=lambda r: r["created_at"])
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        return [a for a in pool.map(lambda x: attempt(*x), [(r, k) for r in runs for k in range(1, r["run_attempt"] + 1)]) if a]


def common(a):
    """Whether so many files failed in the attempt that they had one cause"""
    return sum(not ok for ok in a.first.values()) > COMMON


def blobs(wanted):
    """{(sha, file): the file's blob then}, for those this checkout has"""
    wanted = sorted(wanted)
    out = subprocess.run(["git", "cat-file", "--batch-check=%(objectname)"], cwd=ROOT, capture_output=True, text=True,
                         input="".join(f"{sha}:{f}\n" for sha, f in wanted)).stdout.splitlines()
    return {k: line for k, line in zip(wanted, out) if not line.endswith("missing")}


def beside(tries, i, f):
    """The nearest tries of f before and after the ith, of another commit"""
    for step in (-1, 1):
        k = i + step
        while 0 <= k < len(tries) and (f not in tries[k].first or tries[k].sha == tries[i].sha):
            k += step
        if 0 <= k < len(tries):
            yield tries[k]


def tally(tries, blob=blobs):
    """A row for each test that failed, the most often failing first"""
    count = collections.Counter(f for a in tries for f in a.first)
    failures = collections.defaultdict(list)
    for i, a in enumerate(tries):
        for f, ok in a.first.items():
            if not ok:
                failures[f].append(i)
    passed = {(a.sha, f) for a in tries for part in (a.first, a.second) for f, ok in part.items() if ok}
    near = {(i, f): [b for b in beside(tries, i, f) if b.first[f]]
            for f, where in failures.items() for i in where if (tries[i].sha, f) not in passed}
    of = blob({(a.sha, f) for (i, f), others in near.items() for a in [tries[i], *others]} if near else set())
    out = []
    for f, where in failures.items():
        code = sum((tries[i].sha, f) in passed for i in where)
        test = sum(any((tries[i].sha, f) in of and of[tries[i].sha, f] == of.get((b.sha, f)) for b in near.get((i, f), []))
                   for i in where)
        last = tries[where[-1]]
        out.append({"file": f, "failed": len(where), "tries": count[f], "rate": len(where) / count[f], "same_code": code,
                    "same_test": test, "last_run": last.run, "last_date": last.date[:10]})
    return sorted(out, key=lambda r: (-r["same_code"], -r["failed"], r["file"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=30, metavar="N", help="how many finished runs back (default 30)")
    ap.add_argument("--branch", default="dev")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    found = attempts(args.branch, args.runs)
    tries = [a for a in found if not common(a)]
    rows = tally(tries)
    if args.json:
        print(json.dumps(rows, indent=1))
        return
    for a in filter(common, found):
        print(f"{a.date[:10]} {a.run}, attempt {a.number}: {sum(not ok for ok in a.first.values())} files failed, "
              "so one cause: left out")
    total = sum(len(a.first) for a in tries)
    print(f"{len({a.run for a in tries})} runs of {args.branch}, {len(tries)} attempts, {total} results: "
          f"{sum(r['failed'] for r in rows)} failures in {len(rows)} files, {sum(r['same_code'] > 0 for r in rows)} surely unsteady")
    if rows:
        print(f"{'failed':>14}  same code  same test  last")
    for r in rows:
        print(f"{r['failed']:3}/{r['tries']:<3} {r['rate']:6.1%}  {r['same_code']:9}  {r['same_test']:9}  "
              f"{r['last_date']} {r['last_run']}  {r['file']}")


if __name__ == "__main__":
    main()
