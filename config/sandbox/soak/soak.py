"""nightdrive sandbox soak: the desktop in a container of its own through hours of sleeps, cut networks, restarts, hung
services and killed timers' programs, and a report of what broke and when (docs/sandbox.md › The soak).

  soak [--hours N]     starts it and returns: it runs as a unit of its own (nightdrive-sandbox-soak.service)
  soak --once          one short cycle of each kind, some minutes
  soak --on-battery    also without the charger, for half an hour at most (with --once or --hours)
  soak --wait          stays until it has ended: exit 1 when something broke, 2 when it ended early
  soak status [--json] how far it is and where its report is
  soak stop            ends it and removes its container

It acts only inside the container: this computer doesn't sleep and its network isn't touched. On an Apple Silicon Mac each
cycle takes a turn on the GPU of its own; between them, and while it waits for one, the container is frozen, so
others get theirs. It ends by itself on a GPU timeout, on battery power, on low disk or memory (guard.py)."""
import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "hypr/scripts")]
import box  # noqa: E402
import gpu_turn  # noqa: E402
import guard  # noqa: E402
import report  # noqa: E402

REPO = HERE.parents[2]
UNIT = "nightdrive-sandbox-soak.service"
CACHE = (Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive").resolve()
STATE = CACHE / f"sandbox-{box.ID}"         # config/sandbox/sandbox's own folder for the container
CODE = CACHE / "soak-code"
HOURS, MOST_HOURS, BATTERY_HOURS = 6, 72, 0.5
# Sleep and network the most often, as in use. A sleep stays under the 90 s systemd-sleep gives its hook
ORDER = ("sleep", "network", "restart", "sleep", "stall", "network", "oneshot")
LENGTHS = {"sleep": (5, 20, 45, 75), "network": (5, 15, 40), "restart": (0,), "stall": (0,), "oneshot": (0,)}
QUIET_S = 240           # s without a word from a cycle before it counts as hung
NEW_BOXES = 5           # containers started again after one broke, before the run gives up
AGAIN_S = 20            # s before one that didn't start is tried again
DUMP_S = 60             # s a crash's core dump may take to be written, and so to be in the journal
DONE, TIME, REMOVED = "every cycle is done", "the time is up", "its container was removed"
COREDUMP = "MESSAGE_ID=fc2e22bc6ee647b6b90729ab34a250b1"      # systemd-coredump's, which on the host has the container's too


def plan(once=False):
    """(kind, its how-manieth, seconds), without end; each kind once with `once`."""
    counts = dict.fromkeys(LENGTHS, 0)
    while True:
        for kind in dict.fromkeys(ORDER) if once else ORDER:
            n = counts[kind]
            counts[kind] += 1
            yield kind, n, LENGTHS[kind][n % len(LENGTHS[kind])]
        if once:
            return


class Turns:
    """The turn on the GPU that this run has, or not."""

    def __init__(self, note):
        self.note, self.turn = note, None

    def take(self, load=True, need=None):
        t0 = time.monotonic()
        while not self.turn:
            try:
                self.turn = gpu_turn.take("light", with_load=load, need=need)
            except gpu_turn.NoTurn as e:
                if guard.gpu_failed():
                    raise guard.Stopped(str(e)) from None
                self.note(f"still waiting for the GPU: {e}")
        if (waited := time.monotonic() - t0) > 20:
            self.note(f"waited {waited:.0f} s for the GPU or the load")

    def give(self):
        if self.turn:
            turn, self.turn = self.turn, None
            turn.release()


def crashes(since, boxes):
    """[(when, program, signal, log lines)] of the core dumps in this run's containers {id: when it was told to end}: the
    kernel gives them to the host's systemd. Not of what crashed as its container ended."""
    fields = "--output-fields=COREDUMP_TIMESTAMP,COREDUMP_COMM,COREDUMP_SIGNAL_NAME,COREDUMP_CGROUP,MESSAGE"
    r = subprocess.run(["journalctl", "-q", COREDUMP, f"--since=@{since:.0f}", "-o", "json", fields], capture_output=True, text=True, timeout=20)
    out = []
    for line in r.stdout.splitlines():
        got = json.loads(line)
        at = int(got.get("COREDUMP_TIMESTAMP") or got.get("__REALTIME_TIMESTAMP") or 0) / 1e6
        if any(f"libpod-{cid}" in str(got.get("COREDUMP_CGROUP")) and (ended is None or at < ended) for cid, ended in boxes.items()):
            stack = str(got.get("MESSAGE", "")).splitlines()[:25]
            out.append((got.get("__REALTIME_TIMESTAMP"), got.get("COREDUMP_COMM", "?"), got.get("COREDUMP_SIGNAL_NAME", "?"), stack))
    return out


class Run:
    def __init__(self, the_box, rep, turns, check=lambda: None, find_crashes=crashes):
        self.box, self.report, self.turns, self.check, self.find_crashes = the_box, rep, turns, check, find_crashes
        self.began = self.last = time.time()
        self.seen = set()

    def crashed(self):
        """The core dumps since the last look, which may be of a while before it."""
        for when, comm, sig, lines in self.find_crashes(max(self.began, self.last - DUMP_S), self.box.ids):
            if when not in self.seen:
                self.seen.add(when)
                self.report.broke(comm, f"crashed ({sig})", lines)
        self.last = time.time()

    def tell(self, msg):
        self.check()
        if msg["say"] == "found":
            self.report.broke(msg["what"], msg["text"], msg.get("log", ()))
        elif msg["say"] == "log":
            self.report.log(msg["pattern"], msg["times"], msg["line"])
        elif msg["say"] == "sizes":
            self.report.size(msg["sizes"])
        elif msg["say"] == "note":
            self.report.note(msg["text"])

    def start_box(self):
        self.turns.take()
        self.box.up()
        for msg in self.box.run(QUIET_S, do="prepare"):
            self.tell(msg)

    def one(self, kind, n, seconds):
        self.turns.take(need=0)     # frozen, it still has the GPU's queues it drew with
        self.box.thaw()
        self.report.begin(kind, n, seconds)
        try:
            for msg in self.box.run(QUIET_S, do=kind, n=n, seconds=seconds):
                self.tell(msg)
        except box.Broken:
            self.crashed()          # perhaps why
            raise
        self.crashed()
        self.box.freeze()
        self.report.end_cycle()

    def bring_up(self, first):
        """A container that is ready for cycles, tried again when it doesn't start; not the very first, whose trouble (no
        room for a sandbox, no image) is still there the next time."""
        for left in range(0 if first else NEW_BOXES, -1, -1):
            self.check()
            if self.box.removed():
                raise guard.Stopped(REMOVED)
            try:
                self.start_box()
                self.crashed()
                return
            except box.Broken as e:
                if self.box.removed():
                    raise guard.Stopped(REMOVED) from None
                self.crashed()
                self.report.broke("the container", str(e))
                self.box.down()
                if not left:
                    raise guard.Stopped(f"no container starts: {str(e).splitlines()[0][:200]}") from None
            finally:
                self.turns.give()
            time.sleep(AGAIN_S)

    def go(self, cycles):
        """Through the cycles, with a new container when one breaks."""
        broke, up = 0, False
        for kind, n, seconds in cycles:
            self.check()
            if not up:
                self.bring_up(first=not broke)
                up = True
            try:
                self.one(kind, n, seconds)
            except box.Broken as e:
                if not self.box.there():
                    raise guard.Stopped(REMOVED) from None
                self.report.broke("the container", str(e))
                self.report.end_cycle()
                self.box.down()
                up, broke = False, broke + 1
                if broke > NEW_BOXES:
                    raise guard.Stopped(f"{broke} containers broke") from None
                self.report.note("goes on in a new container")
            finally:
                self.turns.give()
        self.check()
        return DONE


# The commands

def about(once, hours):
    def git(*args):
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True).stdout.strip()
    changed = " (with uncommitted changes)" if git("status", "--porcelain") else ""
    return f"{REPO} at {git('log', '-1', '--format=%h %s')[:120]}{changed}; {'each kind once' if once else f'{hours:g} h'}."


def run(folder, once, hours, battery_ok, text):
    """What the unit runs."""
    rep = report.Report(folder, text)
    watch = guard.Guard(CACHE, time.time() + hours * 3600, battery_ok)
    turns = Turns(rep.note)
    the_box = box.Box(CODE, STATE, turns)
    why, runs = "the soak itself failed", Run(the_box, rep, turns, watch.check)
    try:
        watch.start()
        why = runs.go(plan(once))
    except guard.Stopped as e:
        why = str(e)
    except Exception as e:
        why += f": {type(e).__name__}: {e}"
        raise
    finally:
        watch.over.set()
        try:
            runs.crashed()      # one that was still being written when the last cycle was looked at
        except Exception as e:
            rep.note(f"the last look for crashes failed: {e}")
        rep.end(why, why == DONE or (why == TIME and not once))       # before the container goes: that may be what hangs
        turns.give()
        the_box.down()


def tidy():
    """However the run ended (killed too): no container, no copy of the code."""
    # Twice: a container that was just being made when the run was killed shows a moment later
    box.remove(CODE)
    time.sleep(1)
    box.remove(CODE)
    shutil.rmtree(CODE, ignore_errors=True)


def running():
    r = subprocess.run(["systemctl", "--user", "show", "-P", "ActiveState", UNIT], capture_output=True, text=True)
    return r.stdout.strip() in ("active", "activating", "deactivating")


def last():
    """The folder of the run there is, or was last."""
    return max((d for d in report.FOLDER.glob("*") if (d / "report.md").exists()), default=None)


def start(a):
    hours = BATTERY_HOURS if a.once else a.hours
    if not 0 < hours <= MOST_HOURS:
        sys.exit(f"nightdrive sandbox soak: --hours is over 0 and at most {MOST_HOURS}")
    if a.on_battery and hours > BATTERY_HOURS:
        sys.exit(f"nightdrive sandbox soak: --on-battery is for a short one: --once or --hours {BATTERY_HOURS} at most")
    CACHE.mkdir(parents=True, exist_ok=True)
    # From here until the unit runs: a second start, or a stop, would take this one's copy of the code away. Not passed on
    # to what is started
    starting = open(CACHE / "soak.lock", "w")
    if not lock(starting) or running():
        sys.exit("nightdrive sandbox soak: one runs already (nightdrive sandbox soak status)")
    if why := guard.why_not(CACHE, a.on_battery):
        sys.exit(f"nightdrive sandbox soak: not started: {why}")
    folder, text = report.FOLDER / time.strftime("%Y-%m-%d_%H%M%S"), about(a.once, hours)
    box.copy_code(REPO, CODE)
    # The image first, if it has to be built: ten minutes that need no turn on the GPU
    if subprocess.run([str(CODE / "config/sandbox/sandbox"), "--name", box.ID, "_image"]).returncode:
        tidy()
        sys.exit("nightdrive sandbox soak: no image to run")
    # A unit of its own: it outlives the terminal, or the Claude session, that started it, and systemd tidies up after it
    # even when it is killed
    me = [sys.executable, "-I", str(CODE / "config/sandbox/soak/soak.py")]
    r = subprocess.run(
        ["systemd-run", "--user", "--quiet", "--collect", f"--unit={UNIT}", "--description=Nightdrive: sandbox soak",
         "--expand-environment=no", f"--setenv=PATH={os.environ.get('PATH', '/usr/bin')}",
         # mixed: only this program is asked to end; what carries the container's network and its output is in the unit too
         "-p", "KillMode=mixed", "-p", f"ExecStopPost={' '.join(me)} _tidy", "-p", "TimeoutStopSec=90", "-p", "TimeoutStopFailureMode=kill", "-p", f"RuntimeMaxSec={int(hours * 3600 + 1800)}",
         "--", *me, "_run", str(folder), str(hours), text, *(["--once"] if a.once else []),
         *(["--on-battery"] if a.on_battery else [])], text=True, capture_output=True)
    if r.returncode:
        tidy()
        sys.exit(f"nightdrive sandbox soak: {r.stderr.strip()}")
    starting.close()
    print(f"Started: {text}\nIts report, as it goes: {folder}/report.md\nTo end it: nightdrive sandbox soak stop", flush=True)
    if a.wait:
        while running():
            time.sleep(1)
        print((folder / "report.md").read_text())
        sys.exit(outcome(folder))


def outcome(folder):
    """The exit code of a run that has ended: 0 whole and nothing broke, 1 something did, 2 ended early or cut off."""
    last_line = json.loads((folder / "events.jsonl").read_text().splitlines()[-1])
    return 1 if last_line.get("found") else 0 if last_line.get("whole") else 2


def lock(f):
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def status(as_json=False):
    folder, on = last(), running()
    if as_json:
        print(json.dumps({"running": on, "report": str(folder / "report.md") if folder else None}))
    elif not folder:
        print("No soak has been run (nightdrive sandbox soak).")
    else:
        head = [line for line in (folder / "report.md").read_text().splitlines()[2:5] if line]
        if not on and not head[0].startswith("**Ended"):
            print("Cut off without an end:")
        print("\n".join(head) + f"\n{folder}/report.md")


def stop():
    if running():
        subprocess.run(["systemctl", "--user", "stop", UNIT])
        status()
        return
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / "soak.lock", "w") as f:
        if not lock(f):
            sys.exit("nightdrive sandbox soak: one is just being started: stop it once it runs")
        if running():           # its start ended just before the lock was had
            return stop()
        left = CODE.exists() or box.mounted() == str(CODE)
        tidy()
    if left:
        print("None was running; what one had left is gone.")
    else:
        print("No soak is running.")


def main():
    if sys.argv[1:2] == ["_tidy"]:
        return tidy()
    if sys.argv[1:2] == ["_run"]:
        folder, hours, text = sys.argv[2:5]
        return run(folder, "--once" in sys.argv[5:], float(hours), "--on-battery" in sys.argv[5:], text)
    ap = argparse.ArgumentParser(prog="nightdrive sandbox soak", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="?", choices=("status", "stop"))
    ap.add_argument("--hours", type=float, default=HOURS)
    for flag in ("--once", "--on-battery", "--wait", "--json"):
        ap.add_argument(flag, action="store_true")
    a = ap.parse_args()
    if a.what == "status":
        status(a.json)
    elif a.what == "stop":
        stop()
    else:
        start(a)


if __name__ == "__main__":
    main()
