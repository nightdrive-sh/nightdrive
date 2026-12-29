#!/usr/bin/env python3
"""Which of the checkout's files each test really opens (#6212): a test broken by a change elsewhere names neither the
changed file nor its folder, but it opens it. nightdrive verify picks tests by this list, beside its other rules
(config/hypr/scripts/verify_opened.py).

  opened.py DIR FILE     the list from the reports under DIR (check.py --opened --report), as ci.yml's check job makes it

check.py --opened runs the tests under strace, one trace to a test file, as several run side by side. The list is JSON:
the commit it was made of, its time, the files, and for each test the places in files of those it opened. A test that
failed is in it with what it opened until then."""
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import summary  # noqa: E402

# Only what is opened stops the test (--seccomp-bpf), and only opens that worked are written. -y tells the opened file's
# own path, its links followed: a test that links or copies an app's parts into its folder opens the app's
STRACE = ("strace", "-f", "--seccomp-bpf", "-y", "-z", "-qqq", "-s", "0", "-e", "signal=none", "-e", "trace=?open,openat,?openat2")
# Set for a test that runs traced: strace can't trace what another strace does already, and /proc doesn't tell in the guard
TRACED = "NIGHTDRIVE_TEST_TRACED"
OPENED = re.compile(r"= \d+<(/.*?)>(?:\(deleted\))?$")
# A module compiled before the run (guard.py's keep_compiled) is opened in place of its source
COMPILED = re.compile(r"__pycache__/([^/]+)\.[a-z]+-\d+(?:\.opt-\d)?\.pyc$")


def command(output):
    """The start of a command whose opens go to the file output."""
    return [shutil.which(STRACE[0]) or STRACE[0], *STRACE[1:], "-o", output, "-E", f"{TRACED}=1", "--"]


def read(lines, root, tracked):
    """The tracked files among those a trace's lines opened, as paths from root."""
    top = os.path.join(os.path.realpath(root), "")
    paths = {m[1] for m in map(OPENED.search, map(str.rstrip, lines)) if m}
    return {COMPILED.sub(r"\1.py", p[len(top):]) for p in paths if p.startswith(top)} & tracked


class Trace:
    """What the tests of a run open: {test: files} in found, a second try's with the first's."""

    def __init__(self, root):
        if not shutil.which(STRACE[0]):
            sys.exit("strace is not installed (sudo dnf install strace)")
        self.root, self.found = root, {}
        out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True, check=True).stdout
        self.tracked = set(out.split("\0")) - {""}

    @contextlib.contextmanager
    def of(self, f):
        """The start of the command that runs the test f; what it opened is in found afterwards."""
        with tempfile.NamedTemporaryFile("r", prefix="ci-test-opened-", errors="replace") as trace:
            yield command(trace.name)
            self.found[f] = sorted(read(trace, self.root, self.tracked) | set(self.found.get(f, ())))


def merged(reports, commit, now):
    """The list of all the parts' reports together."""
    tests = {t: got for r in reports for t, got in r.get("opened", {}).items()}
    files = sorted({f for got in tests.values() for f in got})
    place = {f: i for i, f in enumerate(files)}
    return {"commit": commit, "time": int(now), "files": files,
            "tests": {t: [place[f] for f in got] for t, got in sorted(tests.items())}}


def missing(reports, parts):
    """Why the reports aren't of all the tests, or ""."""
    gone = [p for p in parts if p.startswith("tests ") and not reports.get(p, {}).get("opened")]
    cut = [p for p, r in reports.items() if r.get("cut") or r.get("unbegun")]
    return "; ".join([f"no list from {p}" for p in gone] + [f"{p} was cut short" for p in cut])


def main():
    folder, path = sys.argv[1:]
    by_part = summary.read(folder)
    why = missing(by_part, summary.expected())
    if why:     # verify takes the latest list, and the one before is better than one that lacks a part
        sys.exit(f"opened.py: no list is made: {why}")
    reports = list(by_part.values())
    # The checkout's, not GITHUB_SHA: the weekly run is main's, on dev's files
    commit = next((r["commit"] for r in reports if r.get("commit")), "")
    whole = merged(reports, commit, time.time())
    with open(path, "w") as fh:
        json.dump(whole, fh, separators=(",", ":"))
    print(f"{len(whole['tests'])} tests open {len(whole['files'])} files, {os.path.getsize(path)} bytes")


if __name__ == "__main__":
    main()
