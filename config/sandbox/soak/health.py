"""What the soak looks at after every cycle, whatever it did: is everything that ran still there, does the desktop answer,
is every state file whole, what new does the log say, and how big has each program grown."""
import json
import os
import re
import subprocess
import time
from pathlib import Path

import bus
import session
import units

HOME = Path.home()
STATE = [HOME / p for p in (".local/state/nightdrive", ".config/nightdrive", ".local/share/nightdrive")]
ANSWER_S = 3            # s in which the desktop has to answer: more is a hang to whoever sits at it
ONE_SHELL_S = 5         # s an old Quickshell has to end beside the new one before the two count as a finding
LOG_LINES = 12          # of a service's log with a finding
# What the container hasn't got, and says so whenever it is asked for
LACKS = ("bluez", "obex", "xdg-desktop-portal")
# A line that tells of trouble. Python's own go to the journal at the priority of anything printed, so by their words
TROUBLE = re.compile(r"Traceback|\b\w*(Error|Exception)\b|\b(error|ERROR|critical|CRITICAL): |segfault|core dumped|Failed with result|"
                     r"Failed to start|Main process exited|timed out")


def run(*cmd, timeout=10):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


def pattern(line):
    """A log line without what differs from one time to the next, to know it again."""
    line = re.sub(r"^\S+ \S+ ", "", line)                 # its time and the host's name
    line = re.sub(r"0x[0-9a-f]+|\b[0-9a-f]{8,}\b", "#", line)
    return re.sub(r"\d+", "#", line)[:160]


def log(since, *more, lines=None):
    r = run("journalctl", "--user", "-q", "--no-pager", "-o", "short-iso", f"--since=@{since:.0f}",
            *(["-n", str(lines)] if lines else []), *more, timeout=20)
    return r.stdout.splitlines() if r else []


def troubles(since):
    """{pattern: (times, a line)} of what the user's journal says went wrong."""
    out = {}
    for line in log(since):
        if TROUBLE.search(line):
            n, first = out.get(p := pattern(line), (0, line))
            out[p] = (n + 1, first)
    return out


def answers():
    """{what: seconds or None} of the desktop's answers: None for one that didn't come."""
    asked = {"Quickshell": ["qs", "ipc", "call", "notifications", "count"], "Hyprland": ["hyprctl", "version"]}
    out, t0 = {}, time.monotonic()
    out["the signal bus"] = time.monotonic() - t0 if bus.ask("state") else None
    for what, cmd in asked.items():
        t0 = time.monotonic()
        r = run(*cmd, timeout=ANSWER_S)
        out[what] = time.monotonic() - t0 if r and r.returncode == 0 else None
    return out


def broken_files():
    """JSON of Nightdrive's that isn't whole. Looked at twice: one may be read in the middle of a write in place."""
    def bad():
        out = set()
        for f in (f for d in STATE for f in d.rglob("*.json")):
            try:
                json.loads(f.read_bytes())
            except ValueError:
                out.add(str(f))
            except OSError:
                pass            # gone meanwhile
        return out
    first = bad()
    if not first:
        return []
    time.sleep(1)
    return sorted(first & bad())


def sizes(names):
    """{name: [pid, MB of memory, open files]} of the desktop's programs and each service's main process."""
    out = {}
    for name, pid in names.items():
        try:
            rss = re.search(r"VmRSS:\s+(\d+)", Path(f"/proc/{pid}/status").read_text())
            out[name] = [pid, round(int(rss[1]) / 1024, 1) if rss else 0, len(os.listdir(f"/proc/{pid}/fd"))]
        except OSError:
            pass
    return out


def lasting_shells(procs):
    """The pids of the desktop's Quickshells; of more than one, those there are once the extra ones have had their time to
    end. Two that stay are two bars on the screen."""
    end = time.monotonic() + ONE_SHELL_S
    while len(shells := session.shells(procs)) > 1 and time.monotonic() < end:
        time.sleep(0.2)
        procs = session.processes()
    return [p.pid for p in shells]


class Look:
    """How things are now: what runs (by pid and by systemd's count of its restarts), which units have failed."""

    def __init__(self, us):
        self.us = us
        states = units.show(us)
        self.pids = {u.name: units.main_pid(states.get(u.name, {})) for u in us}
        self.restarts = {u.name: int(states.get(u.name, {}).get("NRestarts") or 0) for u in us}
        procs = session.processes()
        self.desk = {p.comm: p.pid for p in procs.values() if p.comm in ("Hyprland", "kwin_wayland")}
        self.shells = lasting_shells(procs)
        self.count = len(procs)
        r = run("systemctl", "--user", "list-units", "--failed", "--output=json")
        self.failed = {u["unit"] for u in json.loads(r.stdout or "[]")} if r else set()

    def sizes(self):
        short = {u.name: u.short for u in self.us}
        named = {short[n]: pid for n, pid in self.pids.items() if pid} | self.desk
        if self.shells:
            named["Quickshell"] = self.shells[0]
        return {**sizes(named), "processes": [0, self.count, 0]}


def compare(before, now, touched):
    """[(what, text)] of what went away or started again though the cycle did nothing to it (`touched`: unit names)."""
    out = []
    for u in now.us:
        if not now.pids[u.name]:
            out.append((u.short, "isn't running after the cycle"))
        elif u.name not in touched and before.pids[u.name] and now.pids[u.name] != before.pids[u.name]:
            n = now.restarts[u.name] - before.restarts[u.name]
            out.append((u.short, f"started again by itself ({n} restarts): it died though nothing touched it"))
    for name, pid in before.desk.items():
        if now.desk.get(name) != pid:
            out.append((name, "is gone" if name not in now.desk else "died and started again"))
    if len(now.shells) != 1:
        out.append(("Quickshell", f"{len(now.shells)} of the desktop's run"))
    out += [(unit, "has failed") for unit in sorted(now.failed - before.failed) if not any(k in unit for k in LACKS)]
    return out
