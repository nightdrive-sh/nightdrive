"""What ends a soak by itself: the GPU has failed, the Mac is on battery, the disk or the memory runs short, the time is up.
A thread looks every LOOK_S and stops the run with a signal, wherever it is: waiting for its turn on the GPU, in the
middle of a cycle, or while the container is frozen."""
import os
import re
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hypr/scripts"))
import gpu_turn  # noqa: E402

LOOK_S = 5
LEAST_DISK_GB = 20      # btrfs gets slow and strange long before it is full, and the desktop is on the same one
LEAST_MB = 2500         # memory available: the sandbox takes ~1 GB, and what it leaks is the test's, not the user's
SUPPLIES = Path("/sys/class/power_supply")
MEMINFO = Path("/proc/meminfo")


class Stopped(BaseException):
    """The run ends now, for this reason. Not an Exception: a cycle's own trouble is caught, this never is."""


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def on_battery(supplies=None):
    """A battery runs down and no charger is in. A computer without a battery never is; a mouse's doesn't count."""
    draining = False
    for s in (supplies or SUPPLIES).glob("*"):
        kind = read(s / "type")
        if kind != "Battery" and read(s / "online") == "1":
            return False
        if kind == "Battery" and read(s / "scope") != "Device" and read(s / "status") == "Discharging":
            draining = True
    return draining


def memory_mb(meminfo=None):
    for line in read(meminfo or MEMINFO).splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return None


def gpu_failed():
    return gpu_turn.failure() if gpu_turn.applies() else ""


def why_not(folder, battery_ok=False):
    """Why a soak can't go on now, or ""."""
    if line := gpu_failed():
        return f"the GPU has failed: {line}"
    if not battery_ok and on_battery():
        return "on battery power: a soak needs the charger"
    free = shutil.disk_usage(folder).free / 1e9
    if free < LEAST_DISK_GB:
        return f"only {free:.0f} GB free on the disk of {folder}: at least {LEAST_DISK_GB}"
    mb = memory_mb()
    if mb is not None and mb < LEAST_MB:
        return f"only {mb} MB of memory available: at least {LEAST_MB}"
    return ""


class Guard:
    def __init__(self, folder, until, battery_ok=False):
        self.folder, self.until, self.battery_ok = folder, until, battery_ok
        self.reason, self.stopped = "", False
        self.over = threading.Event()

    def start(self):
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(sig, self.stop)
        threading.Thread(target=self.watch, daemon=True).start()

    def stop(self, *_):
        # Once: the end's own steps mustn't be cut short by a second one
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(sig, signal.SIG_IGN)
        self.over.set()
        self.stopped = True
        self.check()

    def check(self):
        """Again before each cycle: an exception on the way out may have taken the first one's place, and no signal comes
        after it."""
        if self.stopped:
            raise Stopped(self.reason or "asked to stop")

    def watch(self):
        before = ""
        while not self.over.wait(LOOK_S):
            try:
                why = why_not(self.folder, self.battery_ok)
            except Exception as e:      # a look that fails is no reason to go on for hours without any
                why = f"can't tell whether it may go on: {type(e).__name__}: {e}"
            # Twice in a row, as a charger's plug may be out for a moment; not for a GPU that has failed. Its numbers aside:
            # a disk that fills says another one at each look
            same = re.sub(r"\d+", "", why)
            if why and (same == before or why.startswith("the GPU")):
                return self.end(why)
            before = same
            if time.time() >= self.until:
                return self.end("the time is up")

    def end(self, why):
        self.reason = why
        os.kill(os.getpid(), signal.SIGTERM)
