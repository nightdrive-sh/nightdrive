#!/usr/bin/env python3
"""nightdrive sandbox crash: kills every Nightdrive service in the container (SIGKILL, as a crash or the OOM killer
does) and looks whether its supervisor brings it back in time, with its state as it was. It runs inside, on the
container's own systemd; config/sandbox/sandbox starts that and this.

About a minute: what doesn't depend on another is killed at once, in three waves. The bus alone, as the sensors and
the bar have to find it again; then the helpers (qs under desktop-shell, a sensor's `pactl subscribe`); then every
other service and every daemon of the session together.

  ok    back in time, its state as before
  skip  not tested: it doesn't run in the container
  gap   not a service's fault but worth mending: what a killed one leaves running
  FAIL  a service or a program of the session that stays down or comes back late, a state that is lost, a program of the
        session with nothing to bring it back: exit 1

  main.py [--json]"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mcp  # noqa: E402
import probes  # noqa: E402
import session  # noqa: E402
import units  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
BUS = "nightdrive-signals.service"
UP_S = 25          # s for everything to run before the first kill
STAY_S = 2         # s the last one back is watched for staying up
QS_KILLS = 3       # times Quickshell is killed in all: what one crash leaves running adds up
PROBE_S = 12       # s for a service's state to be right once it runs


class Report:
    def __init__(self):
        self.rows, self.t0 = [], time.monotonic()

    def add(self, result, what, text, took=None):
        self.rows.append({"result": result, "what": what, "seconds": None if took is None else round(took, 1), "text": text})

    def failed(self):
        return [r for r in self.rows if r["result"] == "FAIL"]

    def text(self):
        order = {"ok": 0, "skip": 1, "gap": 2, "FAIL": 3}
        lines = [f"{r['result']:<4}  {r['what']:<34} {'' if r['seconds'] is None else format(r['seconds'], '.1f') + ' s':>7}  {r['text']}"
                 for r in sorted(self.rows, key=lambda r: order[r["result"]])]
        n = {k: sum(r["result"] == k for r in self.rows) for k in order}
        return "\n".join([*lines, "", f"{n['ok']} ok, {n['skip']} not tested, {n['gap']} gaps, {n['FAIL']} failed "
                          f"({time.monotonic() - self.t0:.0f} s)"])


def settle(tests, timeout=PROBE_S):
    """{unit: finding} of the probes' after(), each tried until it is content or the time is up."""
    left, last, end = dict(tests), {}, time.monotonic() + timeout
    while left and time.monotonic() < end:
        for name, p in list(left.items()):
            try:
                last[name] = p.after()
            except Exception as e:      # a probe's own trouble is a finding of that service, not the end of the run
                last[name] = f"its check failed: {type(e).__name__}: {e}"
            if not last[name]:
                del left[name]
        time.sleep(0.2)
    return last


def kill_units(us, tests, report):
    """One wave of services: killed at the same moment, timed until each runs again, then their probes."""
    before = units.show(us)
    was = {n: units.main_pid(s) for n, s in before.items()}
    for u in [u for u in us if not units.kill(was[u.name])]:
        report.add("FAIL", u.short, "wasn't running when its turn to be killed came")
        us = [x for x in us if x is not u]
    if not us:
        return
    mine = {u.name: tests[u.name] for u in us if u.name in tests}
    for p in mine.values():
        p.down()
    back = units.wait_running(us, max(u.limit for u in us), was)
    found = settle({n: p for n, p in mine.items() if n in back})
    time.sleep(STAY_S)
    states = units.show(us)
    for u in us:
        # One start more than before, and still up: "running" alone is also what a service that dies at each start says
        restarts = int(states[u.name]["NRestarts"]) - int(before[u.name]["NRestarts"])
        if u.name in back and (restarts > 1 or not units.main_pid(states[u.name])):
            report.add("FAIL", u.short, f"came back but doesn't stay up ({restarts} restarts)", back[u.name])
        elif u.name not in back:
            s = states.get(u.name, {})
            report.add("FAIL", u.short, f"stays down: {s.get('ActiveState')}, {s.get('Result')} (Restart={u.restart})")
        elif back[u.name] > u.limit:
            report.add("FAIL", u.short, f"back late: its limit is {u.limit:.0f} s", back[u.name])
        elif found.get(u.name):
            report.add("FAIL", u.short, found[u.name], back[u.name])
        else:
            says = f"unit only, {u.stand_in}" if u.stand_in else tests[u.name].says if u.name in tests else ""
            report.add("ok", u.short, says or "runs", back[u.name])


def kill_helpers(us, report):
    states = units.show(us)
    parents = {u.short: units.main_pid(states[u.name]) for u in us if not u.stand_in}
    found = session.helpers(parents)
    shell = session.Shell()
    shell.before()
    old = session.kill_all([p for _, p in found])
    back = session.wait_back([p for _, p in found], old, session.HELPER_S)
    lost = shell.after()
    if not any(p.comm == "qs" for _, p in found):
        report.add("FAIL", "Quickshell", "didn't run under desktop-shell before the test")
    for label, p in found:
        took = back.get(p.pid)
        name = f"{p.name} < {label}"[:34]
        if took is None:
            report.add("FAIL", name, f"not started again in {session.HELPER_S} s by its parent")
        elif p.comm == "qs" and lost:
            report.add("FAIL", name, "; ".join(lost), took)
        else:
            report.add("ok", name, "Do Not Disturb, the notifications and the bar as before" if p.comm == "qs" else "", took)


def kill_shell_again(kept, report):
    """Quickshell's later kills, after kill_helpers' first, and then its own helpers counted. After the wave that takes
    desktop-shell too, whose count of crashes starts over there: at its third in two minutes it leaves the bar off."""
    what = f"Quickshell killed {QS_KILLS} times"
    if not kept:
        report.add("FAIL", what, "it kept no helpers running before the test: nothing to count")
        return
    for _ in range(QS_KILLS - 1):
        found = [("", p) for p in session.shells(session.processes())]
        old = session.kill_all([p for _, p in found])
        if not found or len(session.wait_back([p for _, p in found], old, session.HELPER_S)) < len(found):
            report.add("FAIL", what, "didn't come back each time")
            return
        end = time.monotonic() + session.ANSWER_S        # the next kill only once it runs its helpers
        while (wrong := session.not_one_each(kept)) and time.monotonic() < end:
            time.sleep(0.2)
    report.add("FAIL" if wrong else "ok", what, "; ".join(wrong) or f"one each of its {len(kept)} helpers")


def restart_by_name(report):
    """`nightdrive restart` and the doctor's fix stop a unit that an app opened from it still runs in: the new one has to be
    supervised all the same, and the app left alone."""
    name = "nightdrive-daemon-crashtest.service"
    cmd = [str(Path.home() / ".config/hypr/scripts/daemon"), "restart", "crashtest", "--apps", "--",
           "sh", "-c", "sleep 7701 & exec sleep 7702"]

    def app():
        return set(subprocess.run(["pgrep", "-xf", "sleep 7701"], capture_output=True, text=True).stdout.split())
    subprocess.run(cmd, timeout=30)
    time.sleep(0.5)
    first, opened = units.main_pid(units.show([session.Daemon(name)]).get(name, {})), app()
    try:
        subprocess.run(cmd, timeout=30)         # unsupervised, it would run right here and not end
    except subprocess.TimeoutExpired:
        pass
    now = units.main_pid(units.show([session.Daemon(name)]).get(name, {}))
    good = first and now and now != first and opened and opened <= app()
    report.add("ok" if good else "FAIL", "a restart by name", "supervised, the app opened from it left alone" if good
               else f"pid {first} → {now}, the app {opened or 'never ran'} → {app()}")
    # Nothing of it stays, for the doctor or the list of what was left running
    units.systemctl("stop", name)
    for pid in app():
        units.kill(int(pid))
    (Path(os.environ["XDG_RUNTIME_DIR"]) / "nightdrive/daemons/crashtest").unlink(missing_ok=True)


def run():
    report = Report()
    us = units.services(REPO)
    tests = probes.probes()
    for name in [n for n in tests if n not in {u.name for u in us}]:
        report.add("FAIL", name, "has a probe but no unit file: probes.py is behind")
    for p in tests.values():
        p.prepare()
    units.start(us)
    up = units.wait_running(us, UP_S)
    for u in [u for u in us if u.name not in up]:
        report.add("FAIL", u.short, "doesn't run here before the kill: give it what it needs in probes.py, or name it in units.STAND_IN")
    us = [u for u in us if u.name in up]
    time.sleep(session.SETTLED_S)        # a service that ends right after its start shows by now; helpers count as lasting
    daemons = session.supervised()
    kept = session.watchers()
    for p in session.loose():            # before any kill: what a killed one leaves behind isn't one of its own
        report.add("FAIL", p.name, "no supervisor, gone until the next login once it dies: autostart.lua's daemon()")
    states = units.show(us)
    for u in [u for u in us if not units.main_pid(states[u.name])]:
        report.add("FAIL", u.short, f"ends by itself after its start ({states[u.name]['Result']}), before the kill")
        us.remove(u)
    for name in session.missing(REPO, daemons):
        report.add("skip", name, "the session's: doesn't run here")
    tests |= probes.session_probes()
    us += daemons
    for parent, helper in sorted(session.SLOW):
        report.add("skip", f"{helper} < {parent}", "its parent starts it again by itself, but after a longer wait")
    for u in us:
        if u.name in tests:
            tests[u.name].before()

    assistant = {}
    side = threading.Thread(target=lambda: assistant.update(finding=mcp.test()), daemon=True)
    side.start()

    kill_units([u for u in us if u.name == BUS], tests, report)
    kill_helpers(us, report)
    rest = [u for u in us if u.name != BUS]
    units.wait_running(rest, UP_S)       # one whose helper took it along is up again before its own turn
    kill_units(rest, tests, report)
    kill_shell_again(kept, report)
    restart_by_name(report)
    left = sorted({p.name for p in session.left_behind()})
    if left:
        report.add("gap", "left running", f"by what was killed, beside the new ones: {', '.join(left)}")

    side.join(20)
    finding = assistant.get("finding", "no answer in time")
    report.add("FAIL" if finding else "ok", "MCP server", finding or "a new one works, its change kept and undone")
    return report


def main():
    # Everything here kills, by design: only ever the container's own
    if not Path("/run/.containerenv").exists() or os.environ.get("HOME") != "/home/nd":
        sys.exit("only inside the sandbox: nightdrive sandbox crash")
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    report = run()
    print(json.dumps(report.rows, indent=2) if a.json else report.text())
    sys.exit(1 if report.failed() else 0)


if __name__ == "__main__":
    main()
