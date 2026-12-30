#!/usr/bin/env python3
"""Tests in CI's container on this machine (#6213): Fedora 44, root, UTC, an init, and one core, as many of CI's red runs came
from what the desktop has and CI hasn't, or from a slow machine. nightdrive verify runs a change's new and changed tests so,
ROUNDS times each, before it lands; by hand:

  container.py [--rounds N] [--jobs N] [--cpus N] [--limit SECONDS] FILE…

The slowness is a limit on the container (--cpus), never a load on the machine. The image has what ci.yml installs, by the
same list (packages.txt), and is made anew after a week (AGE), as CI takes the newest packages on each run. The change is
taken as if it were all committed, uncommitted and new files too, and nothing of the user's is mounted but git's objects,
read only. The tests' guard (guard.py) runs in there as in CI, by the same rights.

Not covered: x86_64, which CI runs on, when this machine is an arm64 one.

It is given no GPU, so it takes no turn on it (#6359): one was held for the whole run, up to 15 minutes, and testwin,
the sandboxes and games waited for it. It waits for the load (gpu_turn.wait_load), and for a place among CI's containers,
of which a few run at once (config/sandbox/room.py). inside.sh runs no test should there be a GPU after all.
"""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FEDORA = "44"           # ci.yml's
IMAGE = "nightdrive-ci"
LABEL = "nightdrive.ci"         # on the images, also one whose tag went to a newer
NAME = "nightdrive-sandbox-ci"  # with sandbox's beginning, by which room.py counts them
AGE = 7 * 24 * 3600     # s
ROUNDS = 5
CPUS = 1
JOBS = 4                # side by side on that core, as CI has four workers a machine: a test mostly waits
LIMIT = 900             # s
FULL = 2                # room.py's exit code when there is no place
LOOK = 2                # s between looks for one
PLACE_WAIT = 2700       # s for one before giving up: with six at work, the last waits for two that take LIMIT each
BUILT = 5               # s after which the image was made, or waited for, and the load seen before it is an old one
# As ci.yml's options for its container. Podman hides parts of /proc besides, without which bwrap makes none (guard.py),
# and SELinux would keep the container from git's objects
OPTIONS = ("--init", "--cap-add", "SYS_ADMIN", "--security-opt", "seccomp=unconfined", "--security-opt", "unmask=ALL",
           "--security-opt", "label=disable")
CACHE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "nightdrive")


class NotRun(Exception):
    """The tests weren't run: why, for the user."""


def say_now(line):
    print(line, file=sys.stderr, flush=True)


def podman(*args):
    return subprocess.run(["podman", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL)


@contextlib.contextmanager
def locked(name):
    os.makedirs(CACHE, exist_ok=True)
    with open(os.path.join(CACHE, name), "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def inputs(root):
    """What goes into the image, as its tag: checkouts with other packages each have their own."""
    h = hashlib.sha256(FEDORA.encode())
    for f in ".github/ci/container/Containerfile", ".github/ci/packages.txt", "setup-hyprland-repo.sh":
        with open(os.path.join(root, f), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()[:16]


def made(ref):
    """When the image was made, 0 when there is none."""
    r = podman("image", "inspect", "-f", "{{.Created.Unix}}", ref)
    return int(r.stdout) if r.returncode == 0 else 0


def image(root, say):
    """The image's name, built first when it is missing or old (~1 min)."""
    ref = f"{IMAGE}:{inputs(root)}"
    with locked("ci-image.lock"):       # one builds, the others find it made
        there = made(ref)
        if time.time() - there < AGE:
            return ref
        say(f"building CI's image {ref} (~1 min, 2.3 GB)")
        arch = podman("info", "--format", "{{.Host.Arch}}").stdout.strip()
        # --platform: another architecture's Fedora may be the last pulled (#5768)
        r = podman("build", "--platform", f"linux/{arch}", "--pull=newer", "--no-cache", "--build-arg", f"FEDORA={FEDORA}",
                   "--label", f"{LABEL}=1", "-t", ref, "-f", os.path.join(root, ".github/ci/container/Containerfile"), root)
        if r.returncode:
            if there:
                say("CI's image couldn't be made anew, so the old one is used (no network?)")
                return ref
            raise NotRun("CI's image wasn't built:\n" + "\n".join("  " + x for x in (r.stdout + r.stderr).splitlines()[-15:]))
        # What is as old would be made anew anyway. One that a container uses stays, as rmi refuses it
        for i in set(podman("images", "-q", "--filter", f"label={LABEL}").stdout.split()):
            if time.time() - made(i) >= AGE:
                podman("rmi", i)
        return ref


def commit(root, folder):
    """The change as a commit on HEAD, whose new objects go to folder: the user's index and git folder stay as they are."""
    def git(*args, **env):
        r = subprocess.run(["git", *args], cwd=root, env={**os.environ, **env}, capture_output=True, text=True)
        if r.returncode:
            raise NotRun(f"the change can't be taken as a commit: git {args[0]}: {r.stderr.strip()}")
        return r.stdout.strip()
    objects, index = (git("rev-parse", "--path-format=absolute", "--git-path", p) for p in ("objects", "index"))
    own = {"GIT_INDEX_FILE": os.path.join(folder, "index"), "GIT_OBJECT_DIRECTORY": os.path.join(folder, "objects"),
           "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects}
    os.mkdir(own["GIT_OBJECT_DIRECTORY"])
    shutil.copy(index, own["GIT_INDEX_FILE"])       # its times spare git from reading every file
    git("add", "-A", **own)
    who = {f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "verify"), ("EMAIL", "verify@localhost"))}
    return git("commit-tree", git("write-tree", **own), "-p", "HEAD", "-m", "The change", **own, **who), objects


class Rounds:
    """The container with the tests in it, started; result() waits for it."""

    def __init__(self, process, log):
        self.process, self.log, self.began = process, log, time.monotonic()

    def result(self):
        """({file: what rounds.py says of it}, seconds). NotRun when it says nothing."""
        out = self.process.stdout.read()
        self.process.wait()
        try:
            return json.loads(out.splitlines()[-1]), time.monotonic() - self.began
        except (IndexError, ValueError):
            self.log.seek(0)
            raise NotRun("CI's container ended without a result:\n"
                         + "\n".join("  " + x for x in self.log.read().splitlines()[-15:])) from None


@contextlib.contextmanager
def placed(root, gpu_turn):
    """A place among CI's containers, for the start of one: the block is to have it running at its end, when the next one
    looks. Whether it waited. Who came first starts first, by the lock. NotRun after PLACE_WAIT."""
    os.makedirs(CACHE, exist_ok=True)
    until, waited, none = time.monotonic() + PLACE_WAIT, False, f"no place for CI's container in {PLACE_WAIT // 60} min: "
    with open(os.path.join(CACHE, "ci-start.lock"), "a+") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            waited = True
            fh.seek(0)
            first = f"{fh.read().strip() or 'another'} waits or starts before this"
            say_now(f"Waiting for a place for CI's container: {first}")
            try:
                gpu_turn.lock(fh.fileno(), fcntl.LOCK_EX, until, lambda: None)
            except gpu_turn.NoTurn:
                raise NotRun(none + first) from None
        fh.truncate(0)
        fh.write(os.path.basename(root))
        fh.flush()
        told = False
        while (room := subprocess.run([sys.executable, "-I", os.path.join(root, "config/sandbox/room.py"), "--tests"],
                                      capture_output=True, text=True)).returncode:
            why = room.stderr.strip().removeprefix("nightdrive sandbox: ")
            if room.returncode != FULL:
                raise NotRun(why)
            if time.monotonic() >= until:
                raise NotRun(none + why)
            if not told:
                say_now("Waiting for a place for CI's container: " + why)
            waited = told = True
            time.sleep(LOOK)
        yield waited


@contextlib.contextmanager
def started(root, files, gpu_turn, rounds=ROUNDS, jobs=JOBS, cpus=CPUS, limit=LIMIT, show=False, load_seen=False,
            say=say_now):
    """The Rounds of these test files, running beside what the caller does meanwhile; gone with the block, whatever ends
    it. show: each round's line goes to stderr as it comes. load_seen: the caller has just waited for the load."""
    if not shutil.which("podman"):
        raise NotRun("Podman is not installed (sudo dnf install podman)")
    began = time.monotonic()
    ref = image(root, say)      # before the place, which it doesn't need
    load_seen = load_seen and time.monotonic() - began < BUILT
    name = f"{NAME}-{os.getpid()}"

    def end(number, _frame):
        raise SystemExit(128 + number)
    with tempfile.TemporaryDirectory(prefix="nd-ci-") as folder, open(os.path.join(folder, "log"), "w+") as log:
        sha, objects = commit(root, folder)
        with open(os.path.join(HERE, "container/inside.sh"), encoding="utf-8") as fh:
            script = fh.read()
        cmd = ["podman", "run", "--rm", "--name", name, *OPTIONS, "--cpus", str(cpus), "--tz", "UTC",
               # Its end if we are killed and can't remove it
               "--timeout", str(limit + 120),
               "--label", f"nightdrive.repo={root}", "--label", f"nightdrive.sandbox={name.removeprefix('nightdrive-sandbox-')}",
               "--label", "nightdrive.tests=1",
               "-e", "CI=true", "-e", "GITHUB_ACTIONS=true",
               "-v", f"{objects}:/opt/nd-objects:ro", "-v", f"{folder}/objects:/opt/nd-change:ro",
               ref, "bash", "-c", script, "inside.sh", sha, str(rounds), str(jobs), str(limit), *files]
        # One that is ignored (nohup) stays so
        process, before = None, {n: signal.signal(n, end) for n in (signal.SIGTERM, signal.SIGHUP)
                                 if signal.getsignal(n) != signal.SIG_IGN}
        try:
            with placed(root, gpu_turn) as waited:
                if waited or not load_seen:
                    gpu_turn.wait_load()
                process = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True,
                                           stderr=None if show else log)
                until = time.monotonic() + 30
                while process.poll() is None and time.monotonic() < until and \
                        podman("container", "inspect", "-f", "{{.State.Running}}", name).stdout.strip() != "true":
                    time.sleep(0.1)
            yield Rounds(process, log)
        finally:
            while process and process.poll() is None:
                podman("rm", "-f", "-t", "0", name)
                with contextlib.suppress(subprocess.TimeoutExpired):    # again: Podman may not have made it yet
                    process.wait(1)
            if process:
                process.stdout.close()
            for n, handler in before.items():
                signal.signal(n, handler)


def told(found, seconds, rounds):
    """(findings, notes): a test that failed even once is a finding, as in CI it would be red or unsteady. One that
    skipped tests is a note, as a skip is allowed, but without it the file would look tried (#6252: no Chromium there)."""
    problems = []
    for f, got in found.items():
        if got["failed"]:
            problems += [f"test FAIL in CI's container: {f} ({got['failed']} of {got['ran']} rounds)", got["output"]]
        elif not got["ran"]:
            problems.append(f"test not run in CI's container: {f}: not one round ended in its time "
                            "(.github/ci/container.py --limit SECONDS runs it longer)")
    short = {f: got["ran"] for f, got in found.items() if 0 < got["ran"] < rounds and not got["failed"]}
    notes = [f"CI's container: {len(found)} new or changed tests, {rounds} rounds on one core, {seconds:.0f} s"]
    if short:
        notes.append("CI's container: out of time, so not every round was run: "
                     + ", ".join(f"{f} {n} of {rounds}" for f, n in short.items()))
    for f, got in found.items():
        if got.get("skipped"):
            n = got["skipped"]
            notes.append(f"CI's container: {f} skipped {n} {'test' if n == 1 else 'tests'} there, so not tried: "
                         + ("; ".join(got["reasons"]) or "no reason given"))
    return problems, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rounds", type=int, default=ROUNDS)
    ap.add_argument("--jobs", type=int, default=JOBS, help="how many files side by side")
    ap.add_argument("--cpus", type=float, default=CPUS, help="cores for the whole container")
    ap.add_argument("--limit", type=int, default=LIMIT, metavar="SECONDS")
    ap.add_argument("files", nargs="+", metavar="FILE", help="*_test.py")
    args = ap.parse_args()
    sys.path.insert(0, os.path.join(ROOT, "config/hypr/scripts"))
    import gpu_turn
    files = [os.path.relpath(os.path.abspath(f), ROOT) for f in args.files]
    try:
        with started(ROOT, files, gpu_turn, args.rounds, args.jobs, args.cpus, args.limit, show=True) as job:
            found, seconds = job.result()
    except (NotRun, gpu_turn.NoTurn) as e:
        sys.exit(f"container.py: {e}")
    problems, notes = told(found, seconds, args.rounds)
    print("\n".join([*problems, *notes]))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
