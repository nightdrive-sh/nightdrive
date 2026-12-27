"""What was on the GPU when the kernel said it timed out (#5983): the graphics sensor (signals/sensors/graphics.py) runs
watch() beside its own work, so the turns' log (gpu_history.py) gets it within the second, while they still run.

The driver names no program. Its fault has a vm_slot: a place of 63 that a program's memory gets on the GPU for as long
as it draws, and which goes to another when places run out. Asahi tells nobody whose it was: fdinfo has a client number
that the kernel's log never uses, and the scheduler's tracepoints get 0 for it (rust/kernel/drm/sched.rs, 7.3.9). So the
slot only tells whether several faults are one program's.
"""
import json
import re
import subprocess
import threading
import time

import gpu_history
import gpu_log
import gpu_turn
import gpu_who

BURST = 60          # s without a line after which the next one is a new timeout: 13 came within a second (25.12.2026)
FAULT_AFTER = 3     # s from the first line to reading what the kernel said of them all
RETRY = 5           # s before a journalctl that ended is started again


def user(pid):
    """One outside the turns too, so a browser of the user's: which pages it opened is nobody's business."""
    a = gpu_who.about(pid)
    return {**a, "what": re.sub(r"(\w+://)\S+", r"\1…", a["what"])}


def record(line, at):
    """Who is on the GPU now, at being the kernel's time of its line."""
    have, wait = gpu_turn.everyone()
    users, passed, unseen = gpu_who.gpu_users()
    gpu_history.write("timeout", at=at, line=line, had=[{"kind": k, **gpu_who.about(p)} for p, k in have],
                      waiting=[gpu_who.about(p) for p in wait],
                      users=[{**user(p), "clients": c} for p, c in sorted(users.items())],
                      passed=[f"{gpu_who.about(p)['what'].split(' ')[0]} {p}" for p in passed], unseen=unseen)
    gpu_history.sweep()     # one killed just before it has no end yet


def faults(text):
    """(how many timeouts, ["Unmapped read in vm_slot 0x12 by dVDM_ILD at 0x2ffbdf4440", …] each once) in the kernel's
    words. They are one message over many lines."""
    out = []
    for block in re.findall(r"FaultInfo \{(.*?)^\s*\}", text, re.S | re.M):
        got = dict(re.findall(r"^\s*(\w+): ([^\s,]+)", block, re.M))
        kind = {"true": "read", "false": "write"}.get(got.get("read"), "access")
        said = f"{got.get('reason', '?')} {kind} in vm_slot {got.get('vm_slot', '?')} by {got.get('unit', '?').rstrip('(')} at {got.get('address', '?')}"
        if said not in out:
            out.append(said)
    # Aurora's say which of the program's memories (asid) it was, on the line itself
    for asid in re.findall(gpu_log.AURORA + r"watchdog gave up on a \w+ command of ((?:asid|owner) \d+)", text, re.M):
        said = f"gave up on a command of {asid}"
        if said not in out:
            out.append(said)
    return len(re.findall(r"^asahi .*GPU timeout|" + gpu_log.AURORA + r"(?:GPU timeout|watchdog gave up on a)", text, re.M)), out


def tell_fault(at):
    try:
        text = subprocess.run(gpu_log.since(at - 1), capture_output=True, text=True, errors="replace", timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return
    times, said = faults(text)
    gpu_history.write("fault", at=at, times=times, faults=said)


class Watch:
    """line(text, at) for each of the kernel's lines: the first of a burst is recorded."""

    def __init__(self):
        # A restart of the service reads the last lines again
        self.last = max((r["at"] for r in gpu_history.read() if r["event"] == "timeout"), default=0)

    def line(self, text, at):
        new = at - self.last >= BURST
        self.last = max(self.last, at)
        if new:
            record(text, at)
            threading.Timer(FAULT_AFTER, tell_fault, [at]).start()

    def run(self):
        while True:
            try:
                p = subprocess.Popen(gpu_log.FOLLOW_FAILED, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, errors="replace")
            except OSError as e:
                print(f"graphics: the GPU's log doesn't follow the kernel: {e}", flush=True)
                return
            for entry in p.stdout:
                try:
                    e = json.loads(entry)
                    self.line(str(e["MESSAGE"]).splitlines()[0], int(e["__REALTIME_TIMESTAMP"]) / 1e6)
                except Exception as e:      # noqa: BLE001  the next line must be heard whatever this one was
                    print(f"graphics: the GPU's log: {e!r}", flush=True)
            p.wait()
            time.sleep(RETRY)


def watch():
    """Starts it, on a computer with turns."""
    if gpu_turn.applies():
        threading.Thread(target=Watch().run, name="gpu-timeouts", daemon=True).start()
