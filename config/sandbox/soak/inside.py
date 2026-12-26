#!/usr/bin/env python3
"""The soak's part inside the container (soak.py on the host runs it, as the desktop's user): one cycle at a time, asked
for on stdin, told of on stdout, a JSON line each.

  {"do": "prepare"}                            starts the services, learns what is usual in the log
  {"do": KIND, "n": 7, "seconds": 20}          one cycle (cycles.py), then the same checks after each

It says {"say": "found", "what", "text", "log"} of what broke, "log" of log lines not seen before, "sizes", "ask" when the
host has to do something (sleep, cut, mend) and is waited for, and "done". The services, the probes that try whether each
does its work, and what a killed one must keep are `sandbox crash`'s (../crash)."""
import json
import os
import sys
import time
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "crash")]
import cycles  # noqa: E402
import health  # noqa: E402
import main  # noqa: E402
import probes  # noqa: E402
import session  # noqa: E402
import units  # noqa: E402

REPO = HERE.parents[2]
LOG_GAP_S = 62      # Logs tells of errors in one log once a minute at most (alert.py's GAP): not tried sooner again
HUB_S = 75          # s for the Hub client after a cut: past its waiting request's own end (hub/lib/live.py's WAIT + SLACK)


HUB = "nightdrive-hub-live.service"


class Hub(probes.HubLive):
    """The crash test's, against the Hub at the far end of the cable, with tasks of each cycle's own."""

    @staticmethod
    def serve():
        pass            # `root hub` has started it

    def cycle(self, n):
        self.names = (f"Before cycle {n}.", f"During cycle {n}.")

    def after(self):
        """Without the cycle's number in it: the same fault is one finding in the report, however many cycles have it."""
        if self.joined is not True:
            return super().after()
        return "" if all(map(self.there, self.names)) else "a task added in the cycle isn't on the Hub"

    def got_it(self):
        return self.there(self.names[1])


class LogsAlert(probes.LogsAlert):
    tried = 0

    def before(self):
        super().before()
        self.due = time.monotonic() - self.tried > LOG_GAP_S

    def after(self):
        """One error a try: a second one would be held for a minute, and the next cycle's after it."""
        if not self.due:
            return ""
        if not self.since:
            self.tried = time.monotonic()
            return super().after()
        return "" if probes.bus.came(["log.error"], self.since) else "runs, but sends no log.error"


class Soak:
    def __init__(self, tell, answer):
        self.tell, self.answer = tell, answer
        self.usual, self.tests, self.us, self.hub, self.was_cut = set(), {}, [], HUB, False
        self.count = 0          # of all cycles: n is of the kind's own, and a task by that name may be on the Hub already

    def ask(self, what, **more):
        """The host does it: cut, mend, or sleep for so many seconds, frozen."""
        self.was_cut = self.was_cut or what == "cut" or more.get("cut", False)
        self.tell(say="ask", what=what, **more)
        got = self.answer()
        if got.get("error"):
            raise RuntimeError(f"the host's {what}: {got['error']}")

    def found(self, what, text, since=None, unit=None):
        lines = health.log(since, *(["-u", unit] if unit else []), lines=health.LOG_LINES) if since else []
        self.tell(say="found", what=what, text=text, log=lines)

    def prepare(self):
        since = time.time()
        # The ones that run `sleep` in the crash test have nothing to break here
        self.us = [u for u in units.services(REPO) if not u.stand_in]
        self.tests = {n: p for n, p in probes.probes().items() if n in {u.name for u in self.us}}
        self.tests |= {HUB: Hub(), "nightdrive-logs-alert.service": LogsAlert()}
        for p in self.tests.values():
            if isinstance(p, probes.File):
                p.again = False         # its service isn't killed here: the file has only to be whole and as it was
            p.prepare()
        units.start(self.us)
        up = units.wait_running(self.us, main.UP_S)
        for u in [u for u in self.us if u.name not in up]:
            self.found(u.short, "doesn't run here before the first cycle", since, u.name)
        self.us = [u for u in self.us if u.name in up]
        time.sleep(session.SETTLED_S)
        self.us += session.supervised()
        for name in cycles.time_oneshots(REPO, lambda: self.tell(say="alive")):
            self.tell(say="note", text=f"{name} isn't tested: it does nothing here (no account, or it fails from the start)")
        if not cycles.usual_s:
            self.found("the soak itself", "no timer's program runs here: the oneshot cycles test nothing")
        self.usual = set(health.troubles(0))
        for what, s in health.answers().items():
            if s is None:
                self.found(what, "doesn't answer before the first cycle", since)
        self.tell(say="ready", services=len(self.us))

    def usual_line(self, p, line, touched):
        """Known from before the first cycle, or of what the cycle itself ended."""
        return p in self.usual or any(k in line for k in health.LACKS) or any(name in line for name in touched)

    def settle(self):
        """The probes of what runs, after a cycle: does each still do its work."""
        by_name = {u.name: u for u in self.us}
        hub = self.tests.get(HUB) if HUB in by_name else None
        if hub and self.was_cut:
            t0 = time.monotonic()
            while hub.after() and time.monotonic() - t0 < HUB_S:
                time.sleep(0.5)
            if main.PROBE_S < (took := time.monotonic() - t0) < HUB_S:
                self.tell(say="note", text=f"after a cut the Hub client took {took:.0f} s to send what waited")
        for name, text in main.settle({k: p for k, p in self.tests.items() if k in by_name}).items():
            if text:
                late = f", {HUB_S} s after the network came back" if name == HUB and self.was_cut else ""
                self.found(by_name[name].short, text + late, self.began, name)

    def cycle(self, kind, n, seconds):
        self.began = time.time()
        cycles.open_lock()              # an idle hour locks it, as on the desktop
        before = health.Look(self.us)
        self.count += 1
        self.was_cut = False
        self.tests[HUB].cycle(self.count)
        for p in self.tests.values():
            p.before()
        touched = cycles.KINDS[kind](self, n, seconds) or set()
        self.settle()
        now = health.Look(self.us)
        for what, text in health.compare(before, now, touched):
            unit = next((u.name for u in self.us if u.short == what), None)
            self.found(what, text, self.began, unit)
        for what, s in health.answers().items():
            if s is None:
                self.found(what, f"no answer in {health.ANSWER_S} s after the cycle", self.began)
        for f in health.broken_files():
            self.found(f, "isn't whole JSON", self.began)
        # What is down would be a finding of every later cycle too, and hide what those break: started again, as a user would
        down = [u.name for u in self.us if not now.pids[u.name]]
        if down:
            units.systemctl("reset-failed", *down)
            units.systemctl("start", "--no-block", *down)
            back = units.wait_running([u for u in self.us if u.name in down], main.UP_S)
            self.tell(say="note", text=f"started by the test: {', '.join(sorted(back)) or 'none came back'}")
        for p, (times, line) in health.troubles(self.began).items():
            if not self.usual_line(p, line, touched):
                self.tell(say="log", pattern=p, times=times, line=line)
        self.tell(say="sizes", sizes=now.sizes())
        self.tell(say="done", seconds=round(time.time() - self.began, 1))


def serve():
    out = sys.stdout
    sys.stdout = sys.stderr             # a stray print mustn't get between the lines

    def tell(**msg):
        out.write(json.dumps(msg) + "\n")
        out.flush()

    def answer():
        line = sys.stdin.readline()
        if not line:                    # the host is gone: so is the run
            sys.exit(0)
        return json.loads(line)
    soak = Soak(tell, answer)
    while True:
        want = answer()
        try:
            if want["do"] == "prepare":
                soak.prepare()
            else:
                soak.cycle(want["do"], want["n"], want["seconds"])
        except Exception as e:          # the test's own trouble: told, and the next cycle has its try
            tell(say="found", what="the soak itself", text=f"{type(e).__name__}: {e}", log=traceback.format_exc().splitlines()[-8:])
            if want["do"] == "prepare":
                sys.exit(1)             # no cycle means anything without it: the host takes a new container
            tell(say="done", seconds=0)


if __name__ == "__main__":
    # Everything here stops and restarts things, by design: only ever the soak's own container
    if not (Path("/run/.containerenv").exists() and Path("/sys/power/nightdrive-soak").exists()) or os.environ.get("HOME") != "/home/nd":
        sys.exit("only inside the soak's container: nightdrive sandbox soak")
    serve()
