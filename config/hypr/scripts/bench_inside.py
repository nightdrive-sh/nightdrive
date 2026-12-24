"""nightdrive bench where the desktop's shell runs (#5925): Quickshell's start, and the launcher's and the menus' open.

bench_desktop.py runs it in a sandbox of its own (`sandbox exec`), or with --desk on the desktop itself. Each round
starts the shell anew, then opens the launcher and each menu three times: the first open after a start makes its parts
(cold), the next ones find them made (warm). An open is timed from the start of the command its key runs (`qs ipc call
…`) to its layer's first frame.

    bench_inside.py sandbox|desk COLD WARM ITEM…      # that many starts; shell, launcher, menu-NAME

Prints {"launcher": {"cold": [ms…], "warm": [ms…]}, …} as its last line. On the desk there is no cold start of the
shell: its cache is the user's, which the apps share.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
from bench_events import Events  # noqa: E402

BAR, MENU, LAUNCHER = "nightdrive-bar", "nightdrive-menu", "quickshell"     # their layers' namespaces
START_TIMEOUT, OPEN_TIMEOUT = 30, 2      # s
SETTLE = 2.5        # s for the shell to load what comes after its bar, before anything is opened
PAUSE = 0.4         # s an open one stays, and between two (its closing animation)


def ipc(*args):
    subprocess.run(["qs", "ipc", "call", *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def ready():
    r = subprocess.run(["qs", "ipc", "show"], capture_output=True, text=True, check=False)
    return "target launcher" in r.stdout


def shell_pid():
    """The desktop's shell: plain `qs`, an app's is `qs -p …`. The desk sees the sandboxes' processes too: theirs are in
    a pid namespace of their own."""
    r = subprocess.run(["pgrep", "-x", "-f", "qs"], capture_output=True, text=True, check=False)
    return next((int(p) for p in r.stdout.split() if same_space(p)), None)


def same_space(pid):
    try:
        return os.readlink(f"/proc/{pid}/ns/pid") == os.readlink("/proc/self/ns/pid")
    except OSError:         # ended in between, or another user's
        return False


def started(pid):
    """When pid started, as time.time_ns(), to 10 ms (/proc's clock ticks)."""
    with open(f"/proc/{pid}/stat") as f:
        ticks = int(f.read().rpartition(")")[2].split()[19])
    ago = time.clock_gettime(time.CLOCK_BOOTTIME) - ticks / os.sysconf("SC_CLK_TCK")
    return time.time_ns() - int(ago * 1e9)


def gone(pid, wait=5):
    end = time.monotonic() + wait
    while shell_pid() == pid and time.monotonic() < end:
        time.sleep(0.05)
    return shell_pid() != pid


def start_own(cold):
    """The sandbox's shell started by us: its supervisor ends with `qs kill`. When it started (ns)."""
    pid = shell_pid()
    subprocess.run(["qs", "kill", "--any-display"], capture_output=True, check=False)
    if pid and not gone(pid):
        os.kill(pid, signal.SIGKILL)
        gone(pid)
    if cold:
        shutil.rmtree(os.path.expanduser("~/.cache/quickshell"), ignore_errors=True)
    since = time.time_ns()
    subprocess.Popen(["qs"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    return since


def restart_desk():
    """The desk's shell started again by its supervisor, as `nightdrive restart` does. When the new one started (ns)."""
    old = shell_pid()
    subprocess.run([os.path.join(HERE, "desktop-shell"), "restart"], capture_output=True, check=False)
    end = time.monotonic() + START_TIMEOUT
    while time.monotonic() < end:
        pid = shell_pid()
        if pid and pid != old:
            return started(pid)
        time.sleep(0.02)
    raise SystemExit("bench: the shell didn't start again: nightdrive restart")


def start(events, desk, cold):
    """ms from qs's start to the bar's first frame."""
    since = restart_desk() if desk else start_own(cold)
    came = events.wait("openlayer", lambda d: d == BAR, since, START_TIMEOUT)
    end = time.monotonic() + START_TIMEOUT
    while not ready() and time.monotonic() < end:
        time.sleep(0.1)
    time.sleep(SETTLE)
    return came and (came - since) / 1e6


def opened(events, layer, target, *args):
    """ms from the key's command to the layer's first frame, or None; closed again after."""
    since = time.time_ns()
    ipc(target, *args)
    came = events.wait("openlayer", lambda d: d == layer, since, OPEN_TIMEOUT)
    time.sleep(PAUSE)
    ipc(target, "close")
    time.sleep(PAUSE)
    return came and (came - since) / 1e6


def main(desk, cold, warm, items):
    out = {i: {} for i in items}

    def note(item, kind, ms):
        if ms is not None:
            out[item].setdefault(kind, []).append(ms)
    opens = [i for i in items if i != "shell"]
    with Events() as events:
        for n in range(cold + warm):
            ms = start(events, desk, n < cold)
            if "shell" in items:
                note("shell", "cold" if n < cold and not desk else "warm", ms)
            for item in opens:
                call = ("launcher", "toggle") if item == "launcher" else ("menu", "toggle", item.removeprefix("menu-"))
                for kind in ("cold", "warm", "warm"):
                    note(item, kind, opened(events, LAUNCHER if item == "launcher" else MENU, *call))
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1] == "desk", int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:])
