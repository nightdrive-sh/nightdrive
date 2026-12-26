"""The kinds of cycle the soak goes through, each a function (soak, n, seconds) that returns the names of the units it
restarted or killed itself. n turns the variants: every third network cut is a flapping one, every other sleep loses the network.

  sleep     logind's suspend with all that hangs on it, the container frozen for `seconds`; the lock is up after, and opened
  network   cut for `seconds` with work done meanwhile, or cut and mended four times quickly
  restart   `nightdrive restart`; two at once; every service at once; Hyprland's reload
  stall     services stopped where they are (SIGSTOP) one after another: does the rest answer, do they go on after it
  oneshot   the timers' programs killed midway, then run again"""
import os
import re
import signal
import subprocess
import time
from pathlib import Path

import bus
import health
import session
import units

LOCK = "qs -p .*/greeter/lock\\.qml"
STALL_S = 5             # s each service is stopped in a stall: longer than its clients wait for an answer (3 s)
STALLS = 5              # services a stall cycle takes, the next ones the next time
UNLOCK_S = 12
ONESHOT_S = 60
KILL_AT = (0.15, 0.4, 0.65, 0.9)       # how far into its usual time a oneshot is killed, in turn
# systemd's words for it (259's, and 257's)
SKIPPED = re.compile(r"skipped, unmet condition|Skipped due to 'exec-condition'|skipped because of an unmet condition")
usual_s = {}            # {oneshot: s} it takes here when left alone


def nightdrive(*args, timeout=40):
    return health.run("nightdrive", *args, timeout=timeout)


# The lock

def locked():
    return bool(health.run("pgrep", "-f", LOCK).stdout.strip())


def press(key):
    health.run("hyprctl", "dispatch", f'hl.dsp.send_shortcut({{ mods = "", key = "{key}" }})')


def open_lock():
    """Opens the lock as a user does, by typing (the container's PAM takes any password): whether it is open."""
    end = time.monotonic() + UNLOCK_S
    while locked():
        if time.monotonic() > end:
            return False
        press("a")
        press("Return")
        time.sleep(1.5)
    return True


# The kinds

def sleep(soak, n, seconds):
    down(soak)
    since = time.time()
    soak.ask("sleep", seconds=seconds, cut=n % 2 == 1)
    end = time.monotonic() + 10
    while time.monotonic() < end and not (bus.came(["wake"], since) and locked()):
        time.sleep(0.3)
    for topic, text in (("sleep.before", "before the sleep"), ("wake", "after it")):
        if not bus.came([topic], since):
            soak.found("signals-logind", f"no {topic} {text}", since, "nightdrive-signals-logind.service")
    if not locked():
        soak.found("the lock", "wasn't up after the sleep", since)
    elif not open_lock():
        soak.found("the lock", f"didn't open in {UNLOCK_S} s of typing the password", since)


def network(soak, n, seconds):
    if n % 3 == 2:
        for _ in range(4):
            soak.ask("cut")
            time.sleep(1)
            soak.ask("mend")
            time.sleep(1)
        down(soak)
        return
    soak.ask("cut")
    try:
        down(soak)
        for what, s in health.answers().items():
            if s is None:
                soak.found(what, f"no answer in {health.ANSWER_S} s without a network", soak.began)
        time.sleep(seconds)
        if soak.tests[soak.hub].got_it():
            raise RuntimeError("the Hub got a task with the network cut: the cut didn't cut, so nothing was tested")
    finally:
        soak.ask("mend")


def restart(soak, n, seconds):
    shell, touched = session.Shell(), set()
    shell.ipc("notifications", "clear")
    shell.before()
    was = {p.pid for p in session.shells(session.processes())}
    new_shell = True
    if n % 4 == 0:
        nightdrive("restart")
    elif n % 4 == 1:        # the user's own beside an update's
        both = [subprocess.Popen(["nightdrive", "restart"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(2)]
        for p in both:
            try:
                p.wait(40)
            except subprocess.TimeoutExpired:
                p.kill()
                soak.found("nightdrive restart", "of two at once one doesn't end in 40 s", soak.began)
    elif n % 4 == 2:
        touched = {u.name for u in soak.us}
        units.systemctl("restart", *touched)
        units.wait_running(soak.us, 25)
    else:
        health.run("hyprctl", "reload")
        new_shell = False
    lost = shell.after()
    shell.ipc("notifications", "setDnd", "false")
    now = {p.pid for p in session.shells(session.processes())}
    if new_shell and now & was:
        lost.append("the old Quickshell still runs")
    for text in lost:
        soak.found("Quickshell", f"after {('a restart', 'two restarts at once', 'a restart of all', 'a reload')[n % 4]}: {text}", soak.began)
    down(soak)
    # The supervisor's unit may end and start with its shell: `nightdrive restart` is asked to do just that
    return touched | {"nightdrive-daemon-desktop-shell.service"}


def stall(soak, n, seconds):
    at = n * STALLS % max(1, len(soak.us))
    down(soak)
    for u in (soak.us[at:] + soak.us)[:STALLS]:
        pids = tree(u)
        for pid in pids:
            send(pid, signal.SIGSTOP)
        until = time.monotonic() + STALL_S
        time.sleep(1)
        # Itself aside: a stopped shell doesn't answer, nor a stopped bus
        aside = {"desktop-shell": "Quickshell", "signals": "the signal bus"}.get(u.short)
        for what, s in health.answers().items():
            if s is None and what != aside:
                soak.found(what, f"no answer in {health.ANSWER_S} s while {u.short} hangs", soak.began, u.name)
        time.sleep(max(0, until - time.monotonic()))
        for pid in pids:
            send(pid, signal.SIGCONT)
        soak.tell(say="alive")
    time.sleep(1)


def tree(u):
    """Every process of a unit. What an app opened from the bar runs in is another scope or none here."""
    group = units.systemctl("show", "-P", "ControlGroup", u.name).stdout.strip()
    try:
        return [int(p) for p in Path(f"/sys/fs/cgroup{group}/cgroup.procs").read_text().split()] if group else []
    except OSError:
        return []


def send(pid, sig):
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        pass


def oneshots(repo):
    return [u for u in units.found(repo) if u.type == "oneshot" and not u.template]


def result(u):
    return units.systemctl("show", "-P", "Result", u.name).stdout.strip()


def run_oneshot(u):
    """Runs it to its end: (its result, seconds)."""
    t0 = time.monotonic()
    r = health.run("systemctl", "--user", "start", u.name, timeout=ONESHOT_S)
    return (result(u) if r else f"not done in {ONESHOT_S} s"), time.monotonic() - t0


def time_oneshots(repo, alive):
    """Learns how long each takes: the names of those that do nothing here. One that its Condition skips is a success too
    to systemd, and it forgets the unit with its ConditionResult at once: only the journal tells."""
    idle = []
    for u in oneshots(repo):
        since = time.time()
        res, s = run_oneshot(u)
        if res == "success" and not any(SKIPPED.search(line) for line in health.log(int(since), "-u", u.name)):
            usual_s[u] = s
        else:
            idle.append(u.short)
        alive()
    return idle


def kill_midway(u, part):
    """Starts it and kills it that far into its usual time, sooner when it had ended by then: whether it was hit."""
    for at in (part, part / 2, part / 4, 0):
        units.systemctl("start", "--no-block", u.name)
        time.sleep(usual_s[u] * at)
        units.systemctl("kill", "--signal=KILL", u.name)
        end = time.monotonic() + 5
        while units.systemctl("is-active", u.name).stdout.strip() == "activating" and time.monotonic() < end:
            time.sleep(0.02)
        hit = result(u) == "signal"
        units.systemctl("reset-failed", u.name)
        if hit:
            return True
    return False


def oneshot(soak, n, seconds):
    down(soak)
    part = KILL_AT[n % len(KILL_AT)]
    for u in usual_s:
        if not kill_midway(u, part):
            soak.tell(say="note", text=f"{u.short} ended each time before it could be killed")
        res, _ = run_oneshot(u)
        soak.tell(say="alive")
        if res != "success":
            soak.found(u.short, f"killed {part:.0%} into its run, the next one ends with: {res}", soak.began, u.name)
    return {u.name for u in usual_s}


def down(soak):
    """The work that comes while something is away, as the probes have it (a task added)."""
    for p in soak.tests.values():
        p.down()


KINDS = {"sleep": sleep, "network": network, "restart": restart, "stall": stall, "oneshot": oneshot}
