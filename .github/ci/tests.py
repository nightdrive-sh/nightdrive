"""The repo's unit tests for check.py: every tracked *_test.py, each run on its own as `python3 -I FILE`.

The tests are plain unittest scripts beside the code they test (config/mcp, plugins/*/lib, config/hypr/scripts),
written to be run by hand, so each runs as its own process rather than through one unittest discovery: a test that
patches a module or sys.path can't leak into another, and the report names the file that failed.

Each runs with a home of its own in a throwaway folder and without the desktop's variables (Wayland, Hyprland, the
session bus), the same on a developer's desktop as in CI's container: a test that passes only on a live desktop
fails here too, instead of passing locally and failing in CI. One that needs a desktop, a network or a live service
goes in SKIP with the reason, and is reported as skipped, never left out silently.

No test reaches the user's signal bus (#3816): its XDG_RUNTIME_DIR is the throwaway home, so a sender finds no
emit.sock there, and a sender given a bare environment (no XDG_RUNTIME_DIR) sends nothing rather than fall back to
/run/user/UID. bus_isolation_test.py holds both. Nor the user's files, disks, session or processes (#6177): each runs in
guard.py's file system, where none of them is; with no guard to be had, no test runs. Run a single test through `check.py --test FILE`, not by hand: by
hand it has the desktop's XDG_RUNTIME_DIR, and its signals reach the user's bus and set off their rules.

In CI (--retry) a file that failed runs once more by itself after the rest (#6211): with 1,400 files, one that fails once
in a thousand runs made 7 runs in 10 red. One that passes then is unsteady: named, with its first failure, and the run
stays green, unless the push itself brought or changed that test. It is still a fault to look into, often the product's.
"""
import concurrent.futures
import contextlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402
from shares import ALONE, HEAVY, share  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Tests CI doesn't run, by path, with the reason (a desktop, a network, a live service, or a known failure and its
# Dashboard task). Each is printed as skipped on every run.
SKIP = {}

TIMEOUT = 300    # seconds per file; the slowest (config/backup/lib/versions_test.py) takes 112 alone on a fast machine
NEWS = 60        # seconds between the lines that name the files running now
# An app's window with its keys pressed waits for what each does, however long that takes on a busy machine: the ceiling is
# for a hang, under CI's --limit. Reader's takes a minute and a half alone, and several beside five other verifies; a page's
# slides are watched in six browsers one after another (#5750)
WINDOWS = ("appkeys_test.py", "ownkeys_test.py", "narrowing_test.py", "webviewslide_test.py")
WINDOWS_TIMEOUT = 600
SLOWEST = 15     # files in the list of the slowest at the end
# The desktop's variables, left out so a test can't reach the user's live session or tell it is on one.
DESKTOP_ENV = ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "DBUS_SESSION_BUS_ADDRESS",
               "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
               "QS_CONFIG_PATH", "SWAYSOCK", "QT_QPA_PLATFORM", "QT_QPA_PLATFORMTHEME", "GDK_BACKEND",
               "NIGHTDRIVE_SIGNALS",   # the bus's command: a test that wants one gives its own
               # A Claude session's (one running the tests): Tasks takes its `tasks done` for Claude's, which only
               # marks a task ready (#4054), so a test there would fail as it doesn't in CI
               "CLAUDECODE", "NIGHTDRIVE_MCP", "NIGHTDRIVE_TASK", "NIGHTDRIVE_PM", "NIGHTDRIVE_TASKS_BY")


def discover(root):
    """The *_test.py files git tracks, symlinks left out (they point at files listed themselves)."""
    out = subprocess.run(["git", "ls-files", "-z", "*_test.py"], cwd=root, capture_output=True, check=True).stdout
    return sorted(f for f in out.decode().split("\0")
                  if f and not os.path.islink(os.path.join(root, f)))


def isolated_env(home):
    """The environment without the desktop's variables, with home as HOME: the tests' and check.py's plugin check."""
    env = {k: v for k, v in os.environ.items() if k not in DESKTOP_ENV and not k.startswith("PYTHON")}
    # UTC and C.UTF-8 unless set: CI's container has no zone or locale of its own, and a desktop's must not differ
    env.update(HOME=home, XDG_RUNTIME_DIR=home, TZ=env.get("TZ", "UTC"), LANG="C.UTF-8")
    # The rules' runner asks pgrep whether the screen is locked, which finds the desktop's own lock from here: while
    # the user was away every test whose rule shows or runs something waited for their unlock until its timeout
    # (#4998). A lock file that is never there; a test of the lock gives its own
    env.update(NIGHTDRIVE_RULES_LOCK=os.path.join(home, "no-lock"))
    # CI's checkout belongs to another user than the container's root, and git refuses such a repo unless it is named
    # safe. ci.yml names it in root's ~/.gitconfig, which a throwaway home doesn't have (#4540)
    env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="safe.directory", GIT_CONFIG_VALUE_0=ROOT)
    # Chromium won't start as root with its own sandbox. Maps' map (QtWebEngine) starts with the app (#5998); Chromium
    # itself takes its flags from here through Fedora's start script, so that the apps' own command lines, which must
    # keep the sandbox on a user's machine, stay as they are (#6311)
    if os.geteuid() == 0:
        env.update(QTWEBENGINE_DISABLE_SANDBOX="1", CHROMIUM_USER_FLAGS="--no-sandbox")
    return env


class Running:
    """The test files running now, so that a run cut short can say which they were and end them."""

    def __init__(self, trace=None):
        self.trace = trace    # opened.py's Trace, when the run writes down what each test opens
        self.lock = threading.Lock()
        self.now = {}         # file: (started, process, its output's file)
        self.stopped = False  # no new file starts: the run was cut short

    def start(self, f, cmd, output, **kw):
        """The file's process, in a session of its own so that what it starts can be ended with it. None once stopped."""
        with self.lock:
            if self.stopped:
                return None
            p = subprocess.Popen(cmd, stdout=output, stderr=subprocess.STDOUT, start_new_session=True, **kw)
            self.now[f] = time.monotonic(), p, output.name
            return p

    def end(self, f):
        with self.lock:
            self.now.pop(f, None)

    def list(self):
        """(file, seconds so far, output so far), the longest running first."""
        with self.lock:
            now = sorted(self.now.items(), key=lambda x: x[1][0])
        return [(f, time.monotonic() - started, read(path)) for f, (started, _, path) in now]

    def stop(self):
        with self.lock:
            self.stopped = True
            for _, p, _ in self.now.values():
                kill_group(p)


def kill_group(p):
    """End a test's process and those it started: one left behind would outlive its throwaway home."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:   # it ended in between
        return ""


@contextlib.contextmanager
def on_signals(handler):
    """handler(number, frame) for the signals that end a run; one that is ignored (nohup, a shell's &) stays so."""
    old = {}
    for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(n) != signal.SIG_IGN:
            old[n] = signal.signal(n, handler)
    try:
        yield old
    finally:
        for n, before in old.items():
            signal.signal(n, before)


@contextlib.contextmanager
def ended_with_us():
    """A Running for a caller of run_one in threads (nightdrive verify): a signal that ends the caller ends the tests
    too, as they are in sessions of their own, where the terminal's Ctrl+C or hangup doesn't reach them."""
    running = Running()

    def end(number, _frame):
        running.stop()   # its lock is only ever held by the threads, for a moment
        signal.signal(number, old[number])
        os.kill(os.getpid(), number)   # then as it would have gone
    with on_signals(end) as old:
        yield running


def limit_of(f):
    """The seconds a test file may take."""
    return WINDOWS_TIMEOUT if f.endswith(WINDOWS) else TIMEOUT


def skips(out):
    """(how many tests the file skipped by itself, their reasons) by its output: -v makes unittest name each one's reason."""
    skipped = re.findall(r"skipped=(\d+)", out)
    return int(skipped[-1]) if skipped else 0, sorted(set(re.findall(r"\bskipped ['\"](.*)['\"]$", out, re.M)))


def run_one(root, f, running=None):
    """(file, ok, seconds, summary, tests skipped, output) for one test file."""
    running = running or Running()
    start = time.monotonic()
    ok, out = False, ""
    limit = limit_of(f)
    # The output goes to a file, not a pipe: a process the test left behind would hold a pipe open, and reading it to
    # its end after the timeout waited for that process with no limit at all (#5053)
    with (tempfile.TemporaryDirectory(prefix="ci-test-", ignore_cleanup_errors=True) as home,
          tempfile.NamedTemporaryFile(prefix="ci-test-out-") as output,
          running.trace.of(f) if running.trace else contextlib.nullcontext([]) as traced):
        # -u: what the test prints stays in its place, before the failures that end the output, and shows if it is cut
        p = running.start(f, [*traced, *guard.command(root, home, f), sys.executable, "-I", "-u", f, "-v"], output, cwd=root,
                          env=isolated_env(home), stdin=subprocess.DEVNULL)
        if p:
            try:
                ok, late = p.wait(limit) == 0, ""
            except subprocess.TimeoutExpired:
                late = f"\ntimed out after {limit} s"
            kill_group(p)
            p.wait()
            running.end(f)
            out = read(output.name) + late
    seconds = time.monotonic() - start
    ran = re.findall(r"^Ran (\d+) tests?", out, re.M)
    skipped, reasons = skips(out)
    summary = f"{ran[-1] if ran else '?'} tests" + (f", {skipped} skipped: {'; '.join(reasons)}" if skipped else "")
    return f, ok, seconds, summary, skipped, out


def say(line):
    """Print at once: a log is no terminal, so Python would keep the lines, and a run cut short would lose them."""
    print(line, flush=True)


def telling(out, most):
    """The output's last lines, without -v's line for each test that passed: the failures and their tracebacks."""
    lines = [line for line in out.rstrip().splitlines() if not line.endswith(" ... ok")]
    return "\n".join("  " + line for line in lines[-most:])


class Cut(Exception):
    """The run ends before its tests: its time limit, or a signal."""


def changed_since(root, commits):
    """The test files that differ from the nearest of these commits HEAD comes from: the last one CI passed, not the
    push's own start, as a run cancelled by the next push, or red for a new test, hasn't shown that it passes. None when it has none of them."""
    git = ["git", "-C", root]
    known = set(commits)
    log = subprocess.run([*git, "rev-list", "--topo-order", "HEAD"], capture_output=True, text=True)
    base = next((c for c in log.stdout.split() if c in known), None)
    if not base:
        return None
    out = subprocess.run([*git, "diff", "--name-only", "--no-renames", "-z", base, "HEAD", "--", "*_test.py"],
                         capture_output=True, check=True).stdout
    return set(out.decode().split("\0")) - {""}


def run_files(root, todo, jobs, deadline, again="", trace=None):
    """Run the files side by side and say each one's result as it ends. Returns the results, and the files that were
    running when the run was cut short (by the deadline or a signal), none when it wasn't. again marks the lines of a
    second try, so that whoever reads the log (shares.py, history.py) doesn't take one for the first."""
    running, results, cut = Running(trace), [], []
    signals = []   # only noted: an exception raised by a handler can land inside a lock of the pool's and break it
    with on_signals(lambda number, _: signals.append(number)):
        pool = concurrent.futures.ThreadPoolExecutor(jobs)
        try:
            left = {pool.submit(run_one, root, f, running) for f in todo}
            news = time.monotonic() + NEWS
            while left:
                done, left = concurrent.futures.wait(left, 0.5, concurrent.futures.FIRST_COMPLETED)
                for future in done:
                    f, ok, seconds, summary, _, out = result = future.result()
                    results.append(result)
                    say(f"test: {again}{'ok  ' if ok else 'FAIL'} {f} ({summary}, {seconds:.1f} s)")
                    if not ok:
                        say(telling(out, 60))
                if left and signals:
                    raise Cut(signal.Signals(signals[0]).name)
                if left and deadline and time.monotonic() >= deadline:
                    raise Cut("its time limit")
                if left and time.monotonic() >= news:
                    # For a run that ends without a word, as GitHub's own limit ends it: the container gets no signal
                    say(f"test: {len(results)} of {len(todo)} done, running now: "
                        + ", ".join(f"{f} ({seconds:.0f} s)" for f, seconds, _ in running.list()))
                    news = time.monotonic() + NEWS
        except Cut as why:
            cut = running.list()
            say(f"test: CUT SHORT by {why}: {len(results)} of {len(todo)} files done, {len(cut)} were running:")
            for f, seconds, out in cut:
                say(f"test: CUT  {f} (running for {seconds:.1f} s), its output so far:")
                say(telling(out, 15))
        finally:
            running.stop()
            pool.shutdown(cancel_futures=True)
    return results, [f for f, _, _ in cut]


def run(root, jobs=None, only=None, shard=None, limit=None, retry=False, since=None, report=None, trace=None):
    """Run every test file (or only those, paths relative to root), report each as it ends, and return the number that
    failed. shard (n, of) takes the nth of so many shares, for CI's jobs side by side; limit ends the run after that many
    seconds, saying what was running. retry gives a failed file its second try; since is the commits changed_since takes.
    report, a dict, gets what summary.py shows of the run. trace (opened.py) writes down what each test opens."""
    start = time.monotonic()
    report = {} if report is None else report
    problems = report.setdefault("problems", [])
    try:
        guard.check(os.path.realpath(root))
    except guard.Refused as e:
        say(f"test: no test was run: {e} (.github/ci/guard.py)")
        problems.append(f"no test was run: {e}")
        return 1
    files = tracked = discover(root)
    for f in SKIP:
        if f not in tracked:
            say(f"test: SKIP lists {f}, which is no longer tracked: remove it there")
            problems.append(f"SKIP in tests.py lists {f}, which is no longer tracked")
    if only:
        missing = [f for f in only if f not in tracked]
        for f in missing:
            say(f"test: {f} is not a tracked *_test.py")
        if missing:
            return len(missing)
        files = list(only)
    if shard:
        files = share(files, *shard)
    todo = [f for f in files if f not in SKIP]
    # The ones that keep every core busy by themselves come after the rest, never beside them: a test that drags and waits
    # in a window (Home's columns_test) timed out there (#5667). The ones that measure time come last, one by one (#6215)
    heavy = [f for f in todo if f.endswith(HEAVY)]
    results, cut = [], []
    alone = [f for f in todo if f in ALONE]
    light = [f for f in todo if f not in heavy and f not in alone]
    jobs = jobs or min(8, len(os.sched_getaffinity(0)))
    begun = 0
    for part, side_by_side in (light, jobs), (heavy, jobs), (alone, 1):
        # Not after a run cut short: told by the results, as cut is empty when the last ones were just cleaning up
        if part and len(results) == begun:
            begun += len(part)
            more, cut = run_files(root, part, side_by_side, limit and start + limit, trace=trace)
            results += more
    first = {r[0]: r for r in results if not r[1]}
    second, cut_again = {}, []
    if retry and first and len(results) == len(todo):      # not after a run cut short: it is red, and out of time
        say(f"test: {len(first)} failed, each once more by itself:")
        more, cut_again = run_files(root, sorted(first), 1, limit and start + limit, "again ", trace)
        second = {r[0]: r for r in more}
    unsteady = sorted(f for f, r in second.items() if r[1])
    changed = changed_since(root, since) if unsteady and since is not None else set()
    if changed is None:
        say("test: what the push changed isn't known, so no test that is unsteady passes")
        changed = set(unsteady)
    for f in sorted(SKIP):
        if f in files:
            say(f"test: skip {f}: {SKIP[f]}")
    if len(results) > SLOWEST:
        say("test: the slowest:")
        for f, _, seconds, _, _, _ in sorted(results, key=lambda r: -r[2])[:SLOWEST]:
            say(f"  {seconds:6.1f} s  {f}")
    failed = sorted(set(first) - set(unsteady))
    if failed and (len(results) > 1 or cut_again):   # their output is above, where each ended
        say("test: failed (the output is at its FAIL line above):")
        for f in failed:
            say(f"  {f}" + (" (its second try was cut short)" if f in cut_again else ""))
    if unsteady:
        say("test: unsteady, failed and then passed by itself (the output is at its FAIL line above):")
        for f in unsteady:
            say(f"  {f}" + (": new or changed in this push, so the run is red" if f in changed else ""))
    say(f"test: {len(results) - len(failed)} of {len(todo)} files passed, {sum(r[4] for r in results)} tests skipped by "
        f"their own check, {len(set(SKIP) & set(files))} files left out by SKIP ({time.monotonic() - start:.0f} s)")
    unrun = len(todo) - len(results)
    if unrun:
        say(f"test: {unrun} files have no result, as the run was cut short: {', '.join(cut) or 'none'} running, "
            f"{unrun - len(cut)} not begun")

    def told(f):
        return {"file": f, "output": telling(first[f][5], 60)}
    report.update(files=len(todo), cut=cut, unbegun=unrun - len(cut),
                  failed=[{**told(f), "tries": 2 if f in second else 1} for f in failed],
                  unsteady=[{**told(f), "changed": f in changed} for f in unsteady])
    return len(failed) + sum(f in changed for f in unsteady) + unrun + sum(1 for f in SKIP if f not in tracked)
