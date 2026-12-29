"""An app's window run offscreen for its shared keys' test (#5667), as testwin runs it: its throwaway home
(testwin_home.py: none of the user's data, bus, Hub or Claude) with made-up data, and NIGHTDRIVE_TESTWIN set, so
AppTestKeys gives the keys their focus and AppTestProbe.qml says over IPC what shows. No desktop is needed, so CI runs it
too, and no window or key comes near the user's."""
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "config/hypr/scripts"))
import testwin_home  # noqa: E402

NAME = "TESTWIN-appkeys"
OFFSCREEN = {"QT_QPA_PLATFORM": "offscreen", "QT_QPA_PLATFORMTHEME": "generic", "NO_COLOR": "1"}

# A layer over the screen (PanelWindow) has no backend offscreen, and one fails the whole config: an Item with the
# same calls in its place. By the file's path in the repo
STAND_INS = {
    "config/quickshell/kit/AppImagePreview.qml":
        "import QtQuick\nItem { property var c; property var files: []; property int index: 0; signal dismissed()\n"
        "    function open(list, i, win) {} function step(n) {} }\n",
    "plugins/files/app/QuickLook.qml":
        "import QtQuick\nItem { property QtObject c; property var app; property bool open: false\n"
        "    function toggle() { open = !open } function close() { open = false } }\n",
}


# AppReload's watch, in every app
STAYS = ("reload_watch.py",)

# Ceilings, in seconds, for a machine busy with other tests (six verifies at once, #5750): each wait ends as soon as what
# it is for has come, so an idle machine never sees them, and one that runs out means a hang, not a slow machine
START = 120         # the window's first answer
ANSWER = 90         # one answer from it, over the socket or its IPC
DATA = 60           # until()'s
COMMAND = 60        # the commands a key started
RESTS = 4           # one that neither ran nor waited for a core this long stays (a watch), rather than being slow

# A quit key (⌘Q) ends the program in an abort: QtTest's keyClick runs the program's events before it returns, so the
# quit takes the window and its engine down under the probe's own JS, and Qt aborts with QUIT's words. Any call from QML
# ends so (put off with Qt.callLater, in a SIGSEGV instead). Each left a core of up to 22 MB, over a thousand a day
# (#5845). A limit of 1 has the kernel skip systemd-coredump; 0 would still give the journal an entry each. A crash that
# isn't a quit's then leaves no core either: close() fails the test for it.
NO_CORE = ("prlimit", "--core=1:1")
QUIT = "destroyed while one of its QML signal handlers is in progress"
CRASHES = (signal.SIGABRT, signal.SIGSEGV, signal.SIGBUS, signal.SIGFPE, signal.SIGILL, signal.SIGTRAP)


def children(pid):
    """The processes pid started, by any of its threads."""
    out = set()
    try:
        for task in os.listdir("/proc/%s/task" % pid):
            out |= set(Path("/proc/%s/task/%s/children" % (pid, task)).read_text().split())
    except OSError:                 # it ended in between
        pass
    return out


def working(pids):
    """(whether one of pids, or of what they started, runs or waits for a core or the disk now; what they have used so
    far, to be compared with the next time's: a command that slept both times may have worked in between)"""
    now, used, todo, seen = False, [], list(pids), set()
    while todo:
        pid = todo.pop()
        if pid in seen:
            continue
        seen.add(pid)
        try:
            stat = Path("/proc", pid, "stat").read_text().rpartition(")")[2].split()
        except OSError:
            continue
        now = now or stat[0] in "RD"
        used.append((pid, stat[11], stat[12]))
        todo += children(pid)
    return now, sorted(used)


def stays(cmdline, names):
    """Whether a /proc cmdline is one of the commands named: each word of a name ends one of its arguments, so
    "cli.py watch" is python3 /…/lib/cli.py watch --json, and neither `cli.py devices` nor another program's watch."""
    args = cmdline.decode(errors="replace").split("\0")
    return any(all(any(a.endswith(word) for a in args) for word in name.split()) for name in names)


def mirror(root, folder, to, stand_ins):
    """The checkout root under to, linked but for the app's folder and the kit, whose files are linked one by one with
    the stand-ins among them. The app's folder there: a kit link that leads out of it leads to the mirror's kit."""
    root, to, whole = Path(root), Path(to), {}
    for rel in {folder, "config/quickshell/kit", *(os.path.dirname(f) for f in stand_ins)}:
        whole[rel] = True
        while rel:
            rel = os.path.dirname(rel)
            whole.setdefault(rel, False)
    for rel in sorted(whole):
        (to / rel).mkdir(parents=True, exist_ok=True)
        for f in (root / rel).iterdir():
            name = os.path.normpath(os.path.join(rel, f.name))
            here = to / name
            if name in whole or f.name == ".git":
                continue
            if name in stand_ins:
                here.write_text(stand_ins[name])
            elif f.is_symlink() and not os.path.isabs(os.readlink(f)):
                here.symlink_to(os.readlink(f))         # the kit's link, and Theme.qml's: into the mirror
            else:
                here.symlink_to(f)
    return to / folder


class App:
    """qs -p folder in a home that fill(home, env) wrote. stubs: commands that answer in place of the real ones, name →
    script. stand_ins: files of the checkout in the app's own words, path in the repo → QML (over STAND_INS). stays: the
    app's commands that run as long as it does (stays()). Use as a context; press() and state() go to the window."""

    def __init__(self, folder, fill=None, stubs=None, env=None, root=ROOT, stand_ins=None, stays=()):
        self.log = None
        self.root, self.env = testwin_home.make(repo=str(root), window=NAME)
        for k in ("WAYLAND_DISPLAY", "DISPLAY"):
            self.env.pop(k, None)
        self.env.update(OFFSCREEN, **(env or {}))
        self.home = Path(self.env["HOME"])
        for name, text in (stubs or {}).items():
            path = self.home / ".local/bin" / name
            path.unlink(missing_ok=True)
            path.write_text(text)
            path.chmod(0o755)
        self.proc = self.sock = None
        self.first = None                   # the state its first until() came to: the window with its data, no key pressed
        self.steady, self.stays = set(), (*STAYS, *stays)
        try:
            self.folder = mirror(root, folder, os.path.join(self.root, "tree"), {**STAND_INS, **(stand_ins or {})})
            if fill:
                fill(self.home, self.env)
            self.start()
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def start(self, seconds=START):
        self.log = open(os.path.join(self.root, "log"), "a")
        # Its windows take what other tests leave: beside them one that times its steps failed (Home's columns_test)
        self.proc = subprocess.Popen([*NO_CORE, "nice", "-n", "10", "qs", "-p", str(self.folder)], env=self.env, cwd=self.home, stdout=self.log,
                                     stderr=subprocess.STDOUT)
        end = time.monotonic() + seconds
        # The path from its folder: a socket's whole path may be 107 characters at most
        here = os.open(self.env["XDG_RUNTIME_DIR"], os.O_PATH)
        try:
            while time.monotonic() < end and self.proc.poll() is None and "AppTestProbe.qml[" not in self.output():
                sock = socket.socket(socket.AF_UNIX)
                try:
                    sock.connect("/proc/self/fd/%d/nightdrive/testwin/keys.sock" % here)
                    sock.settimeout(ANSWER)
                    self.sock, self.lines = sock, sock.makefile("r")
                    return
                except OSError:
                    sock.close()
                    time.sleep(0.03)
        finally:
            os.close(here)
        raise AssertionError("%s didn't start:\n%s" % (self.folder, self.output()))

    def output(self):
        return Path(self.root, "log").read_text(errors="replace")[-6000:]

    def running(self):
        return self.proc.poll() is None

    def call(self, target, *args):
        """The app's own IPC, for what no key does."""
        r = subprocess.run(["qs", "ipc", "--pid", str(self.proc.pid), "call", target, *map(str, args)], env=self.env,
                           cwd=self.home, capture_output=True, text=True, timeout=ANSWER)
        return r.stdout.strip()

    def inside(self, target, *args):
        """call() to an IpcHandler in the window's items, over the keys' socket: with no `qs ipc` to start each time."""
        out = self.ask({"call": [target, *args]})
        if "missing" in out:
            raise AssertionError("no %s %s in the window:\n%s" % (target, args[0], self.output()))
        if "failed" in out:
            raise AssertionError("%s %s: %s" % (target, args[0], out["failed"]))
        return out.get("said", "").strip()          # "" once the program has ended, as call()'s

    def busy(self):
        """The commands of the app that run now (a store's reread, a delete), but for those that stay (a watch),
        known by their names: finding one out costs press()'s RESTS each time it starts (#5713, #5715)."""
        pids = children(self.proc.pid)
        for pid in pids - self.steady:
            try:
                if stays(Path("/proc", pid, "cmdline").read_bytes(), self.stays):
                    self.steady.add(pid)
            except OSError:             # it ended in between
                pass
        return pids - self.steady

    def press(self, *chords, quiet=60, **more):
        """The keys, and the window's state once the commands they started are done and it holds still for quiet ms; {}
        when the program ended. A machine busy with other tests is slow to show what a key did: time alone can't tell."""
        s = self.ask({"keys": chords, "quiet": quiet, **more})
        began = rested = time.monotonic()
        before, worked = None, False
        while s:
            left = self.busy()
            if not left:
                if not worked:              # nothing has run since s
                    break
                # What it answered may start another, and s is from before
                s, worked = self.ask({"keys": [], "quiet": quiet}), False
                continue
            worked = True
            now, used = working(left)
            if now or used != before:
                rested, before = time.monotonic(), used
            if time.monotonic() - rested > RESTS or time.monotonic() - began > COMMAND:
                self.steady |= left
                self.tell(left, time.monotonic() - began)
                if time.monotonic() - began > COMMAND:
                    return self.ask({"keys": [], "quiet": quiet})
                continue
            time.sleep(0.02)
        return s

    def tell(self, pids, seconds):
        """What a key was waited for in vain, on stderr: a command that stays and isn't in stays, or one that hangs."""
        for pid in pids:
            try:
                args = Path("/proc", pid, "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            except OSError:
                continue
            if args:                    # one that just ended has none
                print("appkeys: waited %.0f s for %s" % (seconds, args.strip()), file=sys.stderr)

    def ask(self, request):
        try:
            self.sock.sendall((json.dumps(request) + "\n").encode())
            line = self.lines.readline()
        except (BrokenPipeError, ConnectionResetError):
            line = ""
        if not line:
            try:
                self.proc.wait(5)           # quitting: gone in a moment
            except subprocess.TimeoutExpired:
                pass
        return json.loads(line) if line else {}

    def state(self, quiet=60):
        return self.press(quiet=quiet)

    def still(self, quiet=200):
        """The state once it has been as the last answer for quiet ms, or holds still again: only when nothing was done to the
        app since that answer, which is then the first of the two looks."""
        return self.press(quiet=quiet, since=True)

    def hush(self):
        """The state with the notice (the kit's AppToast) sent away, as its time would."""
        return self.press(hush=True)

    def resize(self, width, **more):
        return self.press(quiet=200, width=width, **more)

    def until(self, test, seconds=DATA, quiet=200, still=False):
        """The state once test holds and it is still, or as it is when the time is out. still: the look that found it so is
        the first of the last two."""
        end, s = time.monotonic() + seconds, self.state()
        while s and not test(s) and time.monotonic() < end:
            s = self.state()
        s = (self.still(quiet) if still else self.state(quiet)) if s else s
        self.first = self.first or s
        return s

    def close(self):
        if self.sock:
            self.lines.close()
            self.sock.close()
        if self.proc and self.running():
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.end_children()
        crash = self.log and self.crashed()     # a test may close it twice: told once, and the log is gone by then
        if self.log:
            self.log.close()
            self.log = None
        testwin_home.remove(self.root)
        if crash:
            raise AssertionError(crash)

    def crashed(self):
        """What to say of a program that crashed other than by a quit key; "" for one that didn't."""
        ended = self.proc.poll() if self.proc else None
        if ended is None or -ended not in CRASHES:
            return ""
        said = self.output()
        if -ended == signal.SIGABRT and QUIT in said and "AppTestProbe.qml" in said.split(QUIT)[-1]:
            return ""
        return "%s crashed (%s):\n%s" % (self.folder, signal.Signals(-ended).name, said)

    def end_children(self):
        """What the app started and left (Logs' tail -F outlived it, hundreds of them after a few runs): every process
        whose home is this one's, which nothing outside the test has."""
        mine = ("HOME=%s" % self.home).encode()
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                if mine in Path("/proc", pid, "environ").read_bytes().split(b"\0"):
                    os.kill(int(pid), signal.SIGKILL)
            except OSError:
                pass


def lanes(jobs, run, windows=0):
    """What run says of each of jobs, in their order: run(part) takes every nth of them in one window of its own, one after
    another, and gives a list. For places a test's own probe puts the window in, whatever it was in before: a window each
    took most of such a test's time (#6310). By turns and not by who is free, so that a place always comes after the same."""
    windows = min(len(jobs), windows or min(8, 2 * len(os.sched_getaffinity(0))))
    with ThreadPoolExecutor(windows) as pool:
        done = list(pool.map(run, [jobs[i::windows] for i in range(windows)]))
    return [done[i % windows][i // windows] for i in range(len(jobs))]


def available():
    return bool(shutil.which("qs"))
