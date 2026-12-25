"""nightdrive bench's apps (#5925): each one's time from its start to its window's first frame, on testwin's screen.

The windows open on the test screen, out of the user's sight, in a throwaway home (testwin): so an app has none of the
user's data, and the time is that of its code. A cold start is in a new home, with no QML cache, as after an update; a
warm one in the home of the start before it, closed as the user closes it. The files are in memory in both: only root
could drop them, and the desktop has Qt's open anyway.
"""
import argparse
import importlib.machinery
import importlib.util
import os
import signal
import subprocess
import time

import testwin_home
import verify_apps
from bench_events import Events
from testwin_proc import descendants, send
from testwin_slots import WINDOW, read_slot, write_slot

HERE = os.path.dirname(os.path.realpath(__file__))
WIDTH, HEIGHT = 1400, 900
TIMEOUT = 20        # s for a window to come
SETTLE = 0.4        # s for an app to load what comes after its first frame, before it is closed
QUIT = 0.7          # s for a closed app to quit by itself, before it is killed (Tasks only hides its window)
START = 'date +%s%N > "$0"; exec qs --no-color -p "$1"'    # the start's time from its own process, then the app


def testwin():
    """The testwin command as a module: its file has no .py."""
    loader = importlib.machinery.SourceFileLoader("testwin", os.path.join(HERE, "testwin"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("testwin", loader))
    loader.exec_module(module)
    return module


def apps(root):
    """Every app by its name: {"notes": its Quickshell config's folder}."""
    out = {a.split("/")[1]: os.path.join(root, a) for a in verify_apps.apps(root)}
    out["settings"] = os.path.join(root, "config/settings")
    return out


class Bench:
    """One slot on the test screen for all the starts: with Bench() as b: b.app(folder, cold, warm)."""

    def __init__(self):
        self.tw = testwin()
        self.name = f"{WINDOW}{os.getpid()}"

    def __enter__(self):
        if self.tw.locked():
            self.tw.die(self.tw.LOCKED, 4)
        self.events = Events().__enter__()
        self.tw.place(self.name, WIDTH, HEIGHT, 1.0)
        return self

    def __exit__(self, *_):
        self.tw.close(self.name)
        self.events.__exit__()

    def drop_home(self):
        root = self.tw.home_of(self.name)
        if root:
            testwin_home.remove(root)

    def once(self, env, folder):
        """ms from the start to the first frame, the app closed after."""
        stamp = os.path.join(env["XDG_RUNTIME_DIR"], "bench-start")
        since = time.time_ns()
        proc = None
        try:
            proc = self.tw.start(self.name, ["sh", "-c", START, stamp, folder], env, WIDTH, HEIGHT, TIMEOUT)
            address = self.tw.clients_on(self.name)[0]["address"]
            came = self.events.wait("openwindow", lambda d: f"0x{d.split(',')[0]}" == address, since, 1)
            with open(stamp) as f:
                ms = (came - int(f.read())) / 1e6
            time.sleep(SETTLE)
            self.tw.hyprctl("dispatch", f'hl.dsp.window.close({{ window = "address:{address}" }})')
            return ms
        finally:
            self.end(proc)

    def end(self, proc):
        """The program gone and the slot kept: with our pid, or another testwin would take it for a dead one's."""
        slot = read_slot(self.name)
        pid = proc.pid if proc else slot["pid"]     # start() gave up on it (no window), after noting its pid
        write_slot(self.name, {**slot, "pid": os.getpid()})
        if pid == os.getpid():
            return
        if not self.gone(pid, QUIT):
            # Killed at once: its home is thrown away, and a SIGTERM may take seconds. testwin_proc.py ends after it
            send(signal.SIGKILL, descendants(pid))
            if not self.gone(pid, self.tw.CLOSE_GRACE):
                send(signal.SIGKILL, [pid])

    def gone(self, pid, wait):
        until = time.monotonic() + wait
        while self.tw.alive(pid):
            if time.monotonic() > until:
                return False
            time.sleep(0.02)
        return True

    def app(self, folder, cold, warm):
        """{"cold": [ms…], "warm": [ms…]} of that many starts each; RuntimeError when no window comes."""
        with self.tw.take_turn(self.tw.gpu_turn.weight(["qs", "-p", folder])):     # one each: others get theirs between
            return self.starts(folder, cold, warm)

    def starts(self, folder, cold, warm):
        home = argparse.Namespace(real_home=False, copy=(), fill=None)
        out = {"cold": [], "warm": []}
        try:
            for i in range(max(cold, 1)):       # the last cold start's home is the warm ones'
                self.drop_home()
                env = self.tw.make_home(self.name, home)
                out["cold"].append(self.once(env, folder))
            for _ in range(warm):
                out["warm"].append(self.once(env, folder))
        except SystemExit as e:                 # testwin's die(), which has said why; a signal's goes on
            if e.code != 1:
                raise
            raise RuntimeError("no window came") from e
        except (OSError, IndexError, TypeError, ValueError, subprocess.SubprocessError) as e:
            raise RuntimeError(f"its window went before it was measured ({e})") from e
        return out
