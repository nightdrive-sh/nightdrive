#!/usr/bin/env python3
"""Which test files each of CI's shares runs: dealt out by how long each takes there, so that no share is much longer than
the others (by name alone one took twice another's time, #5998).

  for r in RUN RUN RUN; do gh run view $r --log; done | .github/ci/shares.py
                          writes times.txt anew from runs of CI, passed or not: each file's median over them. Give it
                          three or more, as one's times are its machines' too: one may be 1.4 times slower than another (#6305)

times.txt has the files of LISTED s or more, `seconds path`; one it doesn't have, a new test's too, counts as OTHER. So it
may be old: a share only gets longer by what has changed since. Make it anew when a share nears 8 minutes (ci.yml); it says
then which files have grown too long for one."""
import heapq
import os
import re
import statistics
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
TIMES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "times.txt")
LISTED = 20
LONG = 150      # s: half of a file's limit (tests.py), which a slower machine with busy neighbours may take the rest of
WORKERS = 4     # the cores of a machine of CI's
OTHER = 3       # s: what the rest take, on average
# Its shared keys pressed in five places are a few windows at once: on a machine's 4 cores, after the rest (#5667)
HEAVY = "appkeys_test.py"
# These measure time against a limit: last of all and one by one, not even beside a heavy one. With three others beside it
# Files' load, near its budget, came over it (#6215)
ALONE = ("config/signals/signals_perf_test.py", "config/hypr/scripts/bench_budget_test.py")
# These keep more than a core busy from start to end (rclone or a slicer started hundreds of times over), where a window's
# test mostly waits. Side by side they slow each other: three on one machine took half as long again and more, and two of them went
# over their limit (#5998)
BUSY = re.compile(r"plugins/(photos/lib/cloud_|forge/lib/)")
# These open several windows at once, as many as twice a machine's cores. Tasks' and Files' in one share, begun together
# beside two more, took 4-5 times their time, and Settings' apps_test went over its limit there (#6018)
MANY = re.compile(r".*/app/ownkeys_test\.py$|config/settings/moved_test\.py$|plugins/files/app/hands_test\.py$")
RESULT = re.compile(r"test: (?:ok  |FAIL) (\S+_test\.py) \(.*, ([\d.]+) s\)\s*$")


def times():
    with open(TIMES) as fh:
        return {f: float(s) for s, f in (line.split() for line in fh if line.strip() and not line.startswith("#"))}


def wall(files, took):
    """The seconds these take on a machine of CI's, each of its workers taking the next one"""
    ends = [0.0] * WORKERS
    for f in files:
        heapq.heapreplace(ends, ends[0] + took.get(f, OTHER))
    return max(ends)


def share(files, n, of, took=None):
    """The nth of so many shares, its longest files first. The heavy ones run after the rest, so a share waits for its
    longest: those of a length go together, as many to a share as it takes. The busy ones go to the share with the least of
    them, so as few as can be run side by side; those of many windows are dealt before them, one to a share while
    there are shares enough, and weigh as much as all the cores do for their time, so that little that is long is beside
    them. The others, from the longest, go to the share with the least so far. The ones that run alone are dealt first of
    all, a share each while there are enough, and hold all the cores too."""
    took = times() if took is None else took
    alone = sorted((f for f in files if f in ALONE), key=lambda f: (-took.get(f, OTHER), f))
    files = [f for f in files if f not in ALONE]
    heavy, light = ([f for f in sorted(files, key=lambda f: (-took.get(f, OTHER), f)) if f.endswith(HEAVY) == h] for h in (True, False))
    each = -(-len(heavy) // of) or 1
    last = [heavy[i * each:(i + 1) * each] for i in range(of)]
    load = [wall(part, took) * WORKERS for part in last]
    first, end = [[] for _ in range(of)], [[] for _ in range(of)]
    for f in alone:
        least = min(range(of), key=lambda i: (len(end[i]), load[i], i))
        end[least].append(f)
        load[least] += took.get(f, OTHER) * WORKERS
    busy, many = [0.0] * of, [0] * of
    for f in sorted(light, key=lambda f: 0 if MANY.match(f) else 1 if BUSY.match(f) else 2):    # the longest first in each still
        if MANY.match(f):
            least = min(range(of), key=lambda i: (many[i], load[i], i))
            many[least] += 1
            load[least] += took.get(f, OTHER) * (WORKERS - 1)       # with its own time below: all the cores for that long
        elif BUSY.match(f):
            least = min(range(of), key=lambda i: (busy[i], load[i], i))
            busy[least] += took.get(f, OTHER)
        else:
            least = min(range(of), key=lambda i: (load[i], i))
        first[least].append(f)
        load[least] += took.get(f, OTHER)
    # The longest first here too, or a busy one that comes late would be what the share waits for
    first[n - 1].sort(key=lambda f: -took.get(f, OTHER))
    return first[n - 1] + last[n - 1] + end[n - 1]


def read(lines):
    """{file: seconds} from CI's log, the median where several runs' logs have it"""
    took = {}
    for m in filter(None, map(RESULT.search, lines)):
        took.setdefault(m[1], []).append(float(m[2]))
    return {f: statistics.median(s) for f, s in took.items()}


def anew(took, old):
    """The new times, and the old one of a file the run has none of: a share cut short says nothing of its slowest, and they
    would be dealt out as if they took no time"""
    return {**{f: s for f, s in old.items() if os.path.exists(os.path.join(ROOT, f))}, **took}


def main():
    took = read(sys.stdin)
    if not took:
        sys.exit("shares.py: no test's result in the log")
    took = anew(took, times() if os.path.exists(TIMES) else {})
    with open(TIMES, "w") as fh:
        fh.write(f"# Written by shares.py from runs of CI: {len(took)} files, {sum(took.values()):.0f} s\n")
        for s, f in sorted(((round(s), f) for f, s in took.items() if s >= LISTED), key=lambda x: (-x[0], x[1])):
            fh.write(f"{s} {f}\n")
    for f, s in sorted(took.items(), key=lambda x: -x[1]):
        if s >= LONG and not f.endswith(HEAVY):
            print(f"shares.py: {f} takes {s:.0f} s: make it faster, or split it by what it tests (#5998)", file=sys.stderr)


if __name__ == "__main__":
    main()
