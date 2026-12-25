"""Nightdrive's systemd user units as the repo has them, and what `nightdrive sandbox crash` does to them.

The list is read from the unit files, not kept by hand: a new service is tested from its first commit, and one that
neither runs in the container nor is named in STAND_IN fails the check, which says what to add."""
import os
import re
import signal
import subprocess
import time
from pathlib import Path

INSTANCE = "crashtest"      # what a template unit (netdrive@, vnc-display@) is started for
START_S = 10                # s a service may take to run again on top of its RestartSec, on a loaded machine
PROPS = ("ActiveState", "SubState", "MainPID", "NRestarts", "Result")

# Services whose program, device or account the container doesn't have. Their unit runs `sleep` in its place, so what is
# tested is the unit alone: that systemd starts it again, with the units bound to it. The report says so.
STAND_IN = {
    "nightdrive-accurate-dictation.service": "needs the GPU and the models",
    "nightdrive-whisper-server.service": "needs the GPU and the models",
    "nightdrive-airplay.service": "needs UxPlay",
    "nightdrive-forge-awake.service": "needs a printer",
    "nightdrive-forge-watch.service": "needs a printer",
    "nightdrive-lan-mouse.service": "needs Lan Mouse",
    "nightdrive-lan-mouse-watchdog.service": "needs Lan Mouse",
    "nightdrive-mail-push.service": "needs a mail account",
    "nightdrive-netdrive@.service": "needs a network drive",
    "nightdrive-signals-graphics.service": "needs a Mac's GPU",
    "nightdrive-vnc-display@.service": "needs a VNC device",
}
DROP_IN = """[Unit]
ConditionPathExists=
[Service]
Type=simple
ExecCondition=
ExecStartPre=
ExecStartPost=
ExecStopPost=
ExecStart=
ExecStart=/usr/bin/sleep infinity
"""


class Unit:
    def __init__(self, path):
        self.path = Path(path)
        self.file = self.path.name
        text = self.path.read_text(encoding="utf-8")
        self.type = self.get(text, "Type") or "simple"
        self.restart = self.get(text, "Restart") or "no"
        self.delay = seconds(self.get(text, "RestartSec") or "100ms")
        self.template = self.file.endswith("@.service")
        self.name = self.file.replace("@.", f"@{INSTANCE}.") if self.template else self.file
        self.short = self.file.removeprefix("nightdrive-").removesuffix(".service")
        self.stand_in = STAND_IN.get(self.file, "")

    @staticmethod
    def get(text, key):
        found = re.findall(rf"^{key}=(.*)$", text, re.M)
        return found[-1].strip() if found else ""

    @property
    def limit(self):
        """Seconds after a kill by which it has to run again."""
        return self.delay + START_S


def seconds(text):
    """RestartSec as the unit files write it: 3, 3s or 100ms."""
    m = re.fullmatch(r"([\d.]+)\s*(ms|s|min)?", text)
    if not m:
        raise ValueError(f"RestartSec={text}: not a time this reads")
    return float(m[1]) * {"ms": 0.001, "min": 60}.get(m[2], 1)


def found(repo):
    """Every unit file of the core and the plugins, as Unit."""
    repo = Path(repo)
    files = [*repo.glob("config/systemd/user/*.service"), *repo.glob("plugins/*/systemd/*.service")]
    return [Unit(f) for f in sorted(files, key=lambda f: f.name)]


def services(repo):
    """The ones that run all the time: a oneshot has an end, and its timer (or its caller) runs it again."""
    return [u for u in found(repo) if u.type != "oneshot"]


def systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def show(units):
    """{name: {property: value}} of all of them in one call."""
    out = systemctl("show", "-p", "Id", *(a for p in PROPS for a in ("-p", p)), "--", *(u.name for u in units)).stdout
    blocks = [dict(line.split("=", 1) for line in b.splitlines() if "=" in line) for b in out.split("\n\n") if b.strip()]
    return {b["Id"]: b for b in blocks}


def main_pid(state):
    """Its process when it really runs; 0 while it is down, starting or waiting for its restart."""
    running = state.get("ActiveState") == "active" and state.get("SubState") == "running"
    return int(state.get("MainPID") or 0) if running else 0


def start(units):
    """Starts each, those of STAND_IN with `sleep` for their program."""
    base = Path(os.path.expanduser("~/.config/systemd/user"))
    for u in units:
        if u.stand_in:
            d = base / f"{u.file}.d"
            d.mkdir(parents=True, exist_ok=True)
            (d / "crash-test.conf").write_text(DROP_IN)
    systemctl("daemon-reload")
    systemctl("reset-failed")
    systemctl("start", "--no-block", *(u.name for u in units))


def kill(pid):
    if pid <= 0:            # a service that is down: 0 would be this program's own process group
        return False
    try:
        os.kill(pid, signal.SIGKILL)
        return True
    except ProcessLookupError:
        return False


def wait_running(units, timeout, was=None):
    """Waits until each unit runs (with another process than `was` {name: pid}); {name: seconds} of those that do."""
    was = was or {}
    t0, back = time.monotonic(), {}
    while time.monotonic() - t0 < timeout and len(back) < len(units):
        states = show(units)
        for u in units:
            pid = main_pid(states.get(u.name, {}))
            if u.name not in back and pid and pid != was.get(u.name):
                back[u.name] = time.monotonic() - t0
        time.sleep(0.1)
    return back
