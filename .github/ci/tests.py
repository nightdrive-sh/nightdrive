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
/run/user/UID. bus_isolation_test.py holds both. Run a single test through `check.py --test FILE`, not by hand: by
hand it has the desktop's XDG_RUNTIME_DIR, and its signals reach the user's bus and set off their rules.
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

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Tests CI doesn't run, by path, with the reason (a desktop, a network, a live service, or a known failure and its
# Dashboard task). Each is printed as skipped on every run.
SKIP = {}

TIMEOUT = 300    # seconds per file; the slowest (config/backup/lib/versions_test.py) takes 112 alone on a fast machine
NEWS = 60        # seconds between the lines that name the files running now
# An app's window with its keys pressed waits for what each does, however long that takes on a busy machine: the ceiling is
# for a hang, under CI's --limit. Reader's takes a minute and a half alone, and several beside five other verifies; a page's
# slides are watched in six browsers one after another (#5750)
WINDOWS = ("appkeys_test.py", "ownkeys_test.py", "webviewslide_test.py")
WINDOWS_TIMEOUT = 600
# Its shared keys pressed in five places are a few windows at once: on a machine's 4 cores, after the rest (#5667)
HEAVY = "appkeys_test.py"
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
    # Chromium won't start as root with its own sandbox, and Maps' map (QtWebEngine) starts with the app (#5998)
    if os.geteuid() == 0:
        env.update(QTWEBENGINE_DISABLE_SANDBOX="1")
    return env


def as_a_user():
    """The start of a test's command where the tests run as root, as in CI's container: root without the two capabilities
    that let it read and write whatever a file's permissions say. So a test of a file that can't be read, or a folder
    that can't be written, holds there as on a desktop, and needs no skip (#5998)."""
    if os.geteuid() != 0 or not shutil.which("setpriv"):
        return []
    return ["setpriv", "--bounding-set", "-dac_override,-dac_read_search", "--inh-caps", "-dac_override,-dac_read_search", "--"]


class Running:
    """The test files running now, so that a run cut short can say which they were and end them."""

    def __init__(self):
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


def run_one(root, f, running=None):
    """(file, ok, seconds, summary, tests skipped, output) for one test file. -v makes unittest name each skip's reason."""
    running = running or Running()
    start = time.monotonic()
    ok, out = False, ""
    limit = WINDOWS_TIMEOUT if f.endswith(WINDOWS) else TIMEOUT
    # The output goes to a file, not a pipe: a process the test left behind would hold a pipe open, and reading it to
    # its end after the timeout waited for that process with no limit at all (#5053)
    with (tempfile.TemporaryDirectory(prefix="ci-test-", ignore_cleanup_errors=True) as home,
          tempfile.NamedTemporaryFile(prefix="ci-test-out-") as output):
        # -u: what the test prints stays in its place, before the failures that end the output, and shows if it is cut
        p = running.start(f, [*as_a_user(), sys.executable, "-I", "-u", f, "-v"], output, cwd=root, env=isolated_env(home),
                          stdin=subprocess.DEVNULL)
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
    skipped = re.findall(r"skipped=(\d+)", out)
    reasons = sorted(set(re.findall(r"\bskipped ['\"](.*)['\"]$", out, re.M)))
    summary = f"{ran[-1] if ran else '?'} tests" + (f", {skipped[-1]} skipped: {'; '.join(reasons)}" if skipped else "")
    return f, ok, seconds, summary, int(skipped[-1]) if skipped else 0, out


def say(line):
    """Print at once: a log is no terminal, so Python would keep the lines, and a run cut short would lose them."""
    print(line, flush=True)


def telling(out, most):
    """The output's last lines, without -v's line for each test that passed: the failures and their tracebacks."""
    lines = [line for line in out.rstrip().splitlines() if not line.endswith(" ... ok")]
    return "\n".join("  " + line for line in lines[-most:])


class Cut(Exception):
    """The run ends before its tests: its time limit, or a signal."""


def run_files(root, todo, jobs, deadline):
    """Run the files side by side and say each one's result as it ends. Returns the results, and the files that were
    running when the run was cut short (by the deadline or a signal), none when it wasn't."""
    running, results, cut = Running(), [], []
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
                    say(f"test: {'ok  ' if ok else 'FAIL'} {f} ({summary}, {seconds:.1f} s)")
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


def share(files, n, of):
    """The nth of so many shares: every of-th file, and every of-th of the heavy ones, dealt out by themselves from the
    other end. By name alone one share had five of them and another one, and the longest share is CI's time (#5998)."""
    heavy = [f for f in files if f.endswith(HEAVY)]
    light = [f for f in files if not f.endswith(HEAVY)]
    return light[n - 1::of] + heavy[of - n::of]


def run(root, jobs=None, only=None, shard=None, limit=None):
    """Run every test file (or only those, paths relative to root), report each as it ends, and return the number that
    failed. shard (n, of) takes every of-th file, for CI's jobs side by side; limit ends the run after that many
    seconds, saying what was running."""
    start = time.monotonic()
    files = tracked = discover(root)
    for f in SKIP:
        if f not in tracked:
            say(f"test: SKIP lists {f}, which is no longer tracked: remove it there")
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
    # in a window (Home's columns_test) timed out there (#5667)
    heavy = [f for f in todo if f.endswith(HEAVY)]
    results, cut = [], []
    light = [f for f in todo if f not in heavy]
    for part in (light, heavy):
        if part and (part is light or len(results) == len(light)):      # not after a run cut short
            more, cut = run_files(root, part, jobs or min(8, len(os.sched_getaffinity(0))), limit and start + limit)
            results += more
    for f in sorted(SKIP):
        if f in files:
            say(f"test: skip {f}: {SKIP[f]}")
    if len(results) > SLOWEST:
        say("test: the slowest:")
        for f, _, seconds, _, _, _ in sorted(results, key=lambda r: -r[2])[:SLOWEST]:
            say(f"  {seconds:6.1f} s  {f}")
    failed = sorted(r[0] for r in results if not r[1])
    if failed and len(results) > 1:   # their output is above, where each ended
        say("test: failed (the output is at its FAIL line above):")
        for f in failed:
            say(f"  {f}")
    say(f"test: {len(results) - len(failed)} of {len(todo)} files passed, {sum(r[4] for r in results)} tests skipped by "
        f"their own check, {len(set(SKIP) & set(files))} files left out by SKIP ({time.monotonic() - start:.0f} s)")
    unrun = len(todo) - len(results)
    if unrun:
        say(f"test: {unrun} files have no result, as the run was cut short: {', '.join(cut) or 'none'} running, "
            f"{unrun - len(cut)} not begun")
    return len(failed) + unrun + sum(1 for f in SKIP if f not in tracked)
