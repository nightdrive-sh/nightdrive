"""nightdrive verify's tests by what they open (#6212), beside its rules by name (related_tests in verify).

A test broken by a change elsewhere often names nothing of it: alert_test runs an installer that sources the kit's
app.sh. CI writes down each Thursday which files every test opens (.github/ci/opened.py), and verify fetches that list
with gh, at most once a day, into CACHE. It only ever adds tests: without gh, a network or a list, the rules by name
are what there was before, and a test newer than the list is theirs.
"""
import collections
import json
import os
import subprocess
import time

CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "nightdrive", "ci-opened")
ASK = 24 * 3600         # s between looks for a newer list
OLD = 21 * 24 * 3600    # s: a list older than this is said: CI's weekly run doesn't make one
MOST = 40       # tests that run for what they open, beside the ones by name: a kit file is opened by 319 (the median, #6212)
ALIKE = 4       # of one part of the repo, before the other parts have had their turn


def gh(root, *args):
    """gh api's answer, None without one: no gh, no login, no network"""
    try:
        r = subprocess.run(["gh", "api", *args], cwd=root, capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None if r.returncode else r.stdout


def valid(data):
    """The list in these bytes, None when they are something else"""
    try:
        got = json.loads(data)
        n = len(got["files"])
        ok = isinstance(got["time"], int) and all(0 <= i < n for places in got["tests"].values() for i in places)
        return got if ok else None
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def fetch(root, have):
    """The bytes of CI's latest list when it is newer than the one from the artifact `have`: (its id, bytes) or None"""
    import io
    import zipfile
    answer = gh(root, "repos/{owner}/{repo}/actions/artifacts?name=opened&per_page=30")
    try:
        # Not one a fork's pull request made: its run is the repo's too, with the fork's own ci.yml
        ours = [a for a in json.loads(answer or b"{}").get("artifacts", []) if not a["expired"]
                and a["workflow_run"]["head_repository_id"] == a["workflow_run"]["repository_id"]]
        newest = max(ours, key=lambda a: a["created_at"], default=None)
        if not newest or str(newest["id"]) == have:
            return None
        data = gh(root, f"repos/{{owner}}/{{repo}}/actions/artifacts/{newest['id']}/zip")
        with zipfile.ZipFile(io.BytesIO(data or b"")) as z:
            return str(newest["id"]), z.read("opened.json")
    except (ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile):
        return None


def read(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return b""


def write(path, data):
    """At once, as several verifies run side by side"""
    new = f"{path}.{os.getpid()}"
    with open(new, "wb") as fh:
        fh.write(data)
    os.replace(new, path)


def load(root, now=None):
    """The newest list there is, or None. What CI has is looked for at most once in ASK."""
    now = now or time.time()
    path, asked = os.path.join(CACHE, "opened.json"), os.path.join(CACHE, "artifact")
    try:
        os.makedirs(CACHE, exist_ok=True)
        if not os.path.exists(asked) or not 0 <= now - os.path.getmtime(asked) < ASK:
            have = read(asked) if valid(read(path)) else b""      # a list lost or broken here is fetched again
            got = fetch(root, have.decode(errors="replace"))
            new = got and valid(got[1])
            if new:
                write(path, got[1])
            write(asked, got[0].encode() if new else have)      # its time says when CI was asked, also in vain
    except OSError:
        pass
    return valid(read(path))


def pick(listed, files, all_tests, named, area=os.path.dirname):
    """(tests to run, tests left to CI) of those that open one of the changed files, besides the `named` ones, which run
    anyway. A kit file is opened by hundreds: MOST run, the nearest first, and that is the test that opens the fewest
    files. Its own subject is a larger part of it, and an app's whole window comes last. The changed files take turns,
    the one with the fewest tests first, so that one the whole kit's tests open doesn't fill the places of the others. Of each part of the repo (area) ALIKE
    go first: Photos' 16 cloud tests are much the same to app.sh, and left alert_test 52nd."""
    if not listed:
        return [], []
    known, changed = set(all_tests) - set(named), set(files)
    place = {i: f for i, f in enumerate(listed["files"]) if f in changed}
    of = collections.defaultdict(list)
    for t, places in sorted(listed["tests"].items(), key=lambda x: (len(x[1]), x[0])):
        if t in known:
            for i in places:
                if i in place:
                    of[place[i]].append(t)
    for f, tests in of.items():
        seen = collections.Counter()
        rounds = {}
        for t in tests:
            rounds[t] = seen[area(t)] // ALIKE
            seen[area(t)] += 1
        of[f] = sorted(tests, key=rounds.get)       # the nearest first still within each round
    turns = [iter(of[f]) for f in sorted(of, key=lambda f: (len(of[f]), f))]
    order = {}      # a dict for its order: each test once
    while turns:
        for turn in list(turns):
            t = next((t for t in turn if t not in order), None)
            if t:
                order[t] = True
            else:
                turns.remove(turn)
    order = list(order)
    return order[:MOST], order[MOST:]


def said(listed, run, left, area, now=None):
    """What verify says of it all, a line for each thing worth saying"""
    if not listed:
        return ["tests by what they open: no list yet (CI makes it on Thursdays; gh fetches it)"]
    out = []
    if left:
        where = collections.Counter(map(area, left)).most_common()
        out.append(f"tests by what they open: the {len(run)} nearest run, {len(left)} left to CI: "
                   + ", ".join(f"{a} {n}" for a, n in where[:8]) + (", …" if len(where) > 8 else ""))
    days = int(((now or time.time()) - listed["time"]) // 86400)
    if days * 86400 >= OLD:
        out.append(f"tests by what they open: the list is {days} days old (gh run list --workflow ci.yml)")
    return out
