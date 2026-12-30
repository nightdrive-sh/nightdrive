"""nightdrive gpu: whose turn it is on the GPU of an Apple Silicon Mac (#5967).

Its driver doesn't recover from a GPU that hangs: on 25.12.2026 it did twice, with games in hidden windows, a map, Steam's
VM and ten sandboxes on it at once (#5958). So the tools that start such programs take a turn here by themselves
(testwin, sandbox up and crash, games check, verify), and wait for it in one queue:

  heavy   a game, a browser or a WebEngine map: alone
  light   an app of ours in a test window, a sandbox starting: LIGHT_MOST at once, none beside a heavy one

    nightdrive gpu [--json]                      # who has the turn, who waits, the load, whether the GPU has failed
    nightdrive gpu log [N] [--json]              # the last N turns, how each ended, and the GPU's timeouts (gpu_history.py)
    nightdrive gpu run [--light] [--load] -- CMD # CMD in a turn (heavy unless --light); --load: once the load is down too

A turn is a flock on files in $XDG_RUNTIME_DIR/nightdrive/gpu, so one that dies gives its turn back by itself. `turn` is
locked shared by a light one and exclusively by a heavy one; `light-N` are the light ones' places; `gate` is held by
the first in the queue only, or light ones coming one after another would keep a heavy one out for ever.

OLD is the lock Cold Start's sessions take by hand (`flock /tmp/cold-start-gpu.lock CMD`): every turn takes it too, until
Cold Start uses `gpu run`. A tool started by something that has a turn already (that flock, verify) doesn't wait for it.

On an M5 a turn also waits until enough of the GPU's queues are free to leave the desktop its own (gpu_queues.py, #6360):
not at the gate but in a line of its own (`queues`), as a sandbox may have to end its work, in a turn, to free them (#6368).
Work that needs no more of them never waits for them. Who comes later and needs some goes behind those in the line.

A heavy one of `gpu run` that has stopped using the GPU is ended when others wait for it (gpu_stuck.py, #6368).

After a GPU timeout in this boot's kernel log no turn is given: the next one may hang the desktop too.

Only on Apple Silicon Macs, where a hang takes the desktop with it: a PC's driver resets the GPU and goes on. Not in a
container (the host's sandbox has its turn), nor in a test with a runtime folder of its own.
"""
import argparse
import ctypes
import fcntl
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import gpu_history  # noqa: E402
import gpu_log  # noqa: E402
import gpu_queues  # noqa: E402
import gpu_stuck  # noqa: E402
import gpu_who  # noqa: E402
import signal_from  # noqa: E402
from gpu_who import ancestors, parent, words  # noqa: E402,F401  (parent: the tests')

OLD = "/tmp/cold-start-gpu.lock"
LIGHT_MOST = 2
WAIT = 1800             # s for a turn, or for the load to come down, before giving up
TICK = 15               # s between looks at who has it while waiting
SETTLE = 20             # s between two that waited for the load: it is a minute's average, and would let all in at once
LINE = "queues"         # who waits for some of the GPU's queues
NO_TURN = 5             # the exit code without a turn
# Programs known to be heavy by their name; an app of ours is when its QML has a WebEngine view (Maps)
HEAVY = re.compile(r"(.*\.)?(godot|steam|muvm|brave|chrom(e|ium)|google-chrome|firefox|electron|blender)([-_.\d].*)?", re.I)
# A folder a test gives instead of the machine: its load, cores and kernel.log, and the locks
TEST = gpu_history.TEST
IN_TURN = "NIGHTDRIVE_GPU_TURN"     # light or heavy, for what `gpu run` starts: a script that wraps itself in it looks at it
PR_SET_PDEATHSIG = 1


class NoTurn(Exception):
    """No turn: why, for the user."""


class Tick(Exception):
    """TICK s have gone in a wait."""


def fake(name):
    """A test's own value for load, cores or kernel.log; None on the machine."""
    folder = os.environ.get(TEST)
    if not folder:
        return None
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def applies():
    if os.environ.get(TEST):
        return True
    if os.path.exists("/run/.containerenv") or \
            os.path.realpath(os.environ.get("XDG_RUNTIME_DIR") or "/") != f"/run/user/{os.getuid()}":
        return False
    try:
        with open("/proc/device-tree/compatible", "rb") as f:
            return b"apple,arm-platform" in f.read().split(b"\0")
    except OSError:
        return False


def folder():
    return os.environ.get(TEST) or os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/nonexistent", "nightdrive", "gpu")


def path(name):
    if name == "old":
        return os.path.join(os.environ[TEST], "old.lock") if os.environ.get(TEST) else OLD
    return os.path.join(folder(), name)


def failure():
    """This boot's last kernel line of a failed GPU, or "" (none, or a log this user can't read)."""
    said = fake("kernel.log")
    if said is not None:
        return next((line for line in reversed(said.splitlines()) if re.search(gpu_log.FAILED, line)), "")
    try:
        p = subprocess.run(gpu_log.FAILED_SAID, capture_output=True, text=True, timeout=20)
        problem = p.stderr.strip()      # none found is exit 1 too, but says nothing
    except (OSError, subprocess.SubprocessError) as e:
        p, problem = None, str(e)
    if problem:
        say(f"(can't tell whether the GPU has failed, going on: {problem})")
    return p.stdout.strip() if p else ""


def refuse_failed():
    line = failure()
    if line:
        raise NoTurn(f"the GPU has failed since this Mac started, and the next program on it may hang the desktop: "
                     f"restart the Mac first. The kernel's log: {line}")


def load():
    return float(fake("load") or 0) if os.environ.get(TEST) else os.getloadavg()[0]


def cores():
    return int(fake("cores") or 1) if os.environ.get(TEST) else os.cpu_count() or 1


def no_queues(need):
    """Why the GPU hasn't that many queues to give, or ""."""
    return gpu_queues.short(need, gpu_queues.taken(fake("queues")))


# Who has it

def locks(pid, wanted):
    """{path: "heavy" | "light" | "" (open, so waiting for it)} of the wanted files pid has open."""
    out = {}
    try:
        fds = os.listdir(f"/proc/{pid}/fd")
    except OSError:
        return out      # gone, or another user's
    for fd in fds:
        try:
            p = os.readlink(f"/proc/{pid}/fd/{fd}")
            if p not in wanted:
                continue
            with open(f"/proc/{pid}/fdinfo/{fd}", encoding="utf-8") as f:
                line = next((x for x in f if x.startswith("lock:") and "FLOCK" in x), "")
        except OSError:
            continue
        out[p] = "heavy" if "WRITE" in line else "light" if "READ" in line else out.get(p, "")
    return out


def above():
    """The turn this process, or what started it, has already: "heavy", "light" or ""."""
    wanted = {path("turn"), path("old")}
    kinds = {k for pid in (os.getpid(), *ancestors(os.getpid())) for k in locks(pid, wanted).values()}
    return "heavy" if "heavy" in kinds else "light" if "light" in kinds else ""


def everyone():
    """([(pid, "heavy" | "light")] with a turn, [pid] waiting for one): of a family (flock and what it runs) the first."""
    turn, lines = {path("turn"), path("old")}, {path("gate"), path(LINE)}
    wanted, have, wait = turn | lines, {}, set()
    for d in os.listdir("/proc"):
        if d.isdigit() and (found := locks(d, wanted)):
            kinds = {k for p, k in found.items() if p in turn}
            if kinds - {""} and not lines & set(found):
                have[int(d)] = "heavy" if "heavy" in kinds else "light"
            else:       # one still in a line may have half of its turn: it still waits for the rest
                wait.add(int(d))
    first = lambda pids: sorted(p for p in pids if not any(a in pids for a in ancestors(p)))    # noqa: E731
    return [(p, have[p]) for p in first(have)], first(wait - set(have))


# Taking it

def say(text):
    print(text, file=sys.stderr, flush=True)


def said_once():
    """Says who has the turn, again when that changes."""
    last = [""]

    def tell(kind):
        have, wait = everyone()
        who = "; ".join(words(p) for p, _ in have) or "; ".join(words(p) for p in wait if p != os.getpid())
        if who and who != last[0]:
            last[0] = who
            say(f"Waiting for the GPU ({kind}): it is used by {who}")
    return tell


class Turn:
    """What a turn holds, until release() or the process ends. fds: the locks a kept test window's keeper takes over."""

    def __init__(self):
        self.held, self.kind, self.waited = {}, "", False
        self.id = ""        # in the log, until its end is there
        self.how = None     # gpu_history.outcome() of what ran in it, when that is known

    def __enter__(self):
        return self

    def __exit__(self, kind, e, _):
        if isinstance(e, SystemExit):
            self.how = self.how or {"code": e.code if isinstance(e.code, int) else int(e.code is not None)}
        elif e:
            self.how = self.how or {"why": f"stopped by {kind.__name__}: {e}"[:200]}
        self.release()

    def drop(self, name):
        os.close(self.held.pop(name))

    def release(self, why=""):
        turn, self.id = self.id, ""
        try:
            if turn:        # before the next one's start
                gpu_history.write("ended", turn, how=self.how or {"why": why})
        finally:
            for name in list(self.held):
                self.drop(name)

    def hand(self, env):
        """env for a keeper (testwin_proc.py) that takes the turn over with fds(): it tells the log how it ended."""
        return {**env, gpu_history.HANDED: f"{self.id} {gpu_history.file()}"} if self.id else env

    def handed(self, pid):
        if self.id:
            gpu_history.write("handed", self.id, pid=pid, began=gpu_who.began(pid))
            self.id = ""

    def fds(self):
        """A light window left open keeps its place, but not OLD: a forgotten one would hold up Cold Start's own flock,
        which can't say whom it waits for."""
        return [fd for name, fd in self.held.items() if self.kind == "heavy" or name != "old"]


def lock(fd, op, until, tell):
    """flock that waits in the kernel's queue, as polling would lose to those already there, with a look every TICK."""
    armed = [False]

    def ring(*_):
        if armed[0]:
            raise Tick
    before = signal.signal(signal.SIGALRM, ring)
    try:
        while True:
            try:
                armed[0] = True
                signal.setitimer(signal.ITIMER_REAL, max(0.05, min(TICK, until - time.monotonic())))
                fcntl.flock(fd, op)
                armed[0] = False
                return
            except Tick:
                armed[0] = False
                if time.monotonic() >= until:
                    raise NoTurn(gave_up()) from None
                tell()
    finally:
        armed[0] = False
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def gave_up():
    return f"no turn on the GPU in {round(WAIT / 60)} min: " + ("; ".join(words(p) for p, _ in everyone()[0]) or
                                                               "others waited before this")


def open_lock(turn, name):
    # Not followed: /tmp is everyone's
    fd = os.open(path(name), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    turn.held[name] = fd
    return fd


def grab(turn, name, op, until, tell):
    fd = open_lock(turn, name)
    try:
        fcntl.flock(fd, op | fcntl.LOCK_NB)
    except BlockingIOError:
        turn.waited = True
        tell()
        lock(fd, op, until, tell)


def place(turn, until, tell):
    """One of the light ones' places. Only the gate's holder looks for one, so nobody comes before it."""
    while True:
        for i in range(LIGHT_MOST):
            fd = open_lock(turn, f"light-{i}")
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                turn.drop(f"light-{i}")
        turn.waited = True
        tell()
        if time.monotonic() >= until:
            raise NoTurn(gave_up())
        time.sleep(0.5)


def give_way(turn, until, tell):
    """Before a light one: those who wait for OLD by hand aren't at the gate, and the kernel would let one light turn
    after another in beside the one they wait for. So none more comes until they have had theirs."""
    old = path("old")
    while True:
        kinds = [locks(d, {old}).get(old) for d in os.listdir("/proc") if d.isdigit()]
        if not ("light" in kinds and "" in kinds):
            return
        turn.waited = True
        tell()
        if time.monotonic() >= until:
            raise NoTurn(gave_up())
        time.sleep(0.5)


def first_in_line(turn):
    """Takes the line for the queues, unless another is in it."""
    if LINE not in turn.held:
        try:
            fcntl.flock(open_lock(turn, LINE), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            turn.drop(LINE)
    return LINE in turn.held


def wait_queues(turn, need, until):
    """Until the GPU has the queues for it: only the first in its line waits, so nobody comes before it."""
    told = False
    while why := no_queues(need):
        turn.waited = True
        if not told:
            told = True
            say(f"Waiting for the GPU: {why}")
        if time.monotonic() >= until:
            raise NoTurn(f"no turn on the GPU in {round(WAIT / 60)} min: {why}. An idle sandbox holds its own until it is "
                         "removed (nightdrive sandbox list)")
        time.sleep(1)


def take(kind="light", with_load=False, need=None):
    """A Turn, waiting for it. NoTurn when the GPU has failed or it doesn't come in WAIT s. with_load: and for the load,
    looked at again once the turn has come, which may take long. need: how many of the GPU's queues it will take, if not as
    its kind does (gpu_queues.NEED): 0 for work in a sandbox that is up, which has its own."""
    if not with_load:
        return take_now(kind, need)
    waited = False
    while True:
        waited = wait_load() or waited
        turn = take_now(kind, need)
        if not applies() or load() < cores():
            turn.waited = turn.waited or waited
            return turn
        turn.release("given back, as the load had risen meanwhile")
        waited = True


def take_now(kind, need=None):
    turn, need = Turn(), gpu_queues.NEED[kind] if need is None else need
    if not applies():
        return turn
    refuse_failed()
    has = above()
    if has == "heavy" or has == kind:
        turn.id = gpu_history.ask(kind, inside=True)
        gpu_history.write("started", turn.id)
        return turn
    if has:
        raise NoTurn("this runs inside a light turn on the GPU, and needs a heavy one: start it on its own")
    turn.kind = kind
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    turn.id = gpu_history.ask(kind, inside=False)
    until, told = time.monotonic() + WAIT, said_once()
    tell = lambda: told(kind)       # noqa: E731
    op = fcntl.LOCK_EX if kind == "heavy" else fcntl.LOCK_SH
    try:
        while True:
            grab(turn, "gate", fcntl.LOCK_EX, until, tell)
            if need and (not first_in_line(turn) or no_queues(need)):
                turn.drop("gate")       # steps aside for those who need none
                if LINE not in turn.held:
                    grab(turn, LINE, fcntl.LOCK_EX, until, tell)
                wait_queues(turn, need, until)
                continue
            if kind == "light":
                give_way(turn, until, tell)
                place(turn, until, tell)
            grab(turn, "turn", op, until, tell)
            try:
                grab(turn, "old", op, until, tell)
            except OSError as e:        # another user's file by that name: then nobody here holds it either
                say(f"(the old GPU lock isn't used: {e})")
            if not need or not no_queues(need):
                break
            # Taken while it waited: nothing but its place in the line is held meanwhile
            for name in [n for n in turn.held if n != LINE]:
                turn.drop(name)
        if LINE in turn.held:
            turn.drop(LINE)
        turn.drop("gate")
        if turn.waited:
            refuse_failed()         # by the one waited for
    except BaseException as e:
        turn.how = {"refused": f"ended while it waited ({e.code})" if isinstance(e, SystemExit) else str(e) or type(e).__name__}
        turn.release()
        raise
    gpu_history.write("started", turn.id)
    return turn


def wait_load():
    """Until the load is under the core count, for a tool that brings much of it (a run of tests): whether it waited.
    One comes SETTLE s after another, also when the load is low: a minute's average hasn't the first one's yet."""
    if not applies():
        return False
    refuse_failed()
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    until, turn, most, told = time.monotonic() + WAIT, Turn(), cores(), ""
    looked = time.monotonic()
    stamp = path("load-start")

    def settling():
        try:
            return time.time() - os.stat(stamp).st_mtime < SETTLE
        except OSError:
            return False
    with turn:
        grab(turn, "load-gate", fcntl.LOCK_EX, until, lambda: say("Waiting for the load: another waits before this"))
        while (now := load()) >= most or settling():
            if time.monotonic() >= until:
                raise NoTurn(f"the load has stayed over {most} for {round(WAIT / 60)} min ({now:.0f})")
            if time.monotonic() - looked >= TICK:
                looked = time.monotonic()
                refuse_failed()
            why = f"to come under {most}: it is {now:.0f}" if now >= most else "of one that began just now to show"
            if why.split(":")[0] != told:       # not at each change of the number
                told = why.split(":")[0]
                say(f"Waiting for the load {why}")
            time.sleep(1)
        with open(stamp, "w", encoding="utf-8"):
            pass
        os.utime(stamp)
        return bool(told) or turn.waited


def words_of(cmd):
    parts = []
    for a in cmd:       # `sh -c "qs -p app"` too
        try:
            parts += shlex.split(a)
        except ValueError:
            parts.append(a)
    return parts


def apps_in(cmd):
    """The folders of the Quickshell apps a command names."""
    out = []
    for p in words_of(cmd):
        app = os.path.dirname(p) if p.endswith(".qml") else p
        command = os.path.realpath(shutil.which(p) or p)
        if os.path.basename(os.path.dirname(command)) == "bin":     # an app's own command: plugins/maps/bin/maps
            app = os.path.join(os.path.dirname(os.path.dirname(command)), "app")
        if os.path.isfile(os.path.join(app, "shell.qml")):
            out.append(app)
    return out


def weight(cmd):
    """Whether a command is heavy on the GPU: a program known to be, or an app of ours with a WebEngine view."""
    if any(HEAVY.fullmatch(os.path.basename(p.rstrip("/"))) for p in words_of(cmd)):
        return "heavy"
    for app in apps_in(cmd):
        for name in os.listdir(app):
            if name.endswith(".qml"):
                try:
                    with open(os.path.join(app, name), encoding="utf-8", errors="replace") as f:
                        if re.search(r"^\s*import QtWebEngine", f.read(), re.M):
                            return "heavy"
                except OSError:
                    pass
    return "light"


# The command

def run(cmd, kind, with_load, need=None):
    env = {**os.environ, IN_TURN: kind}
    if not applies():
        os.execvpe(cmd[0], cmd, env)

    def end(sig, _):
        raise SystemExit(128 + sig)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(sig) != signal.SIG_IGN:     # nohup's
            signal.signal(sig, end)     # while it waits: the log says so
    with take(kind, with_load, need) as turn:
        # Ended with this process, whose turn is over then. Its locks aren't passed on: what the command leaves running
        # (a sandbox's container) would hold them
        libc, passed, asked = ctypes.CDLL(None), {signal.SIGTERM, signal.SIGHUP}, []
        signal.pthread_sigmask(signal.SIG_BLOCK, passed)        # for signal_from, which tells the log who sent them
        # Inside another's turn it is that one's to end; and a light one's program is mostly a sandbox's start, whose
        # container's time on the GPU isn't its own
        others = gpu_stuck.clients() if kind == "heavy" and turn.held else None
        child = subprocess.Popen(cmd, env=env, preexec_fn=lambda: (
            signal.pthread_sigmask(signal.SIG_UNBLOCK, passed), libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0)))
        signal.signal(signal.SIGINT, signal.SIG_IGN)        # the terminal sends it to the command too

        def pass_on(sig, by):
            asked.append({"signal": gpu_history.name(sig), "by": by})
            child.send_signal(sig)
        signal_from.listen(passed, pass_on)
        # Any that waits: those in line for the GPU's queues may lack the very ones a stuck program has
        watch = gpu_stuck.Watch(child.pid, lambda: everyone()[1], HEAVY, others, say) if others is not None else None
        code = child.wait()
        stuck = watch.over() if watch else ""       # the turn is held until all of a stuck one has ended
        turn.how = gpu_history.outcome(code, asked[0] if asked else None, stuck=stuck)
    return code if code >= 0 else 128 - code


def status(as_json):
    if not applies():
        print(json.dumps({"applies": False}) if as_json else "No turns on this computer's GPU: only an Apple Silicon Mac needs them")
        return 0
    have, wait = everyone()
    failed, queues = failure(), gpu_queues.taken(fake("queues"))
    if as_json:
        print(json.dumps({"applies": True, "turn": [{"pid": p, "kind": k, "what": words(p)} for p, k in have],
                          "waiting": [{"pid": p, "what": words(p)} for p in wait], "load": load(), "cores": cores(),
                          "failed": failed, "queues": queues and {"taken": queues[0], "sandboxes": sum(queues[1].values()),
                                                                  "of": gpu_queues.POOL, "spare": gpu_queues.SPARE}},
                         ensure_ascii=False))
        return 0
    for p, kind in have:
        print(f"{kind}: {words(p)}")
    if not have:
        print("free")
    for p in wait:
        print(f"waits: {words(p)}")
    print(f"load {load():.0f} of {cores()}")
    if queues:
        print(f"queues {queues[0]} of {gpu_queues.POOL}, {sum(queues[1].values())} of them the sandboxes' ({gpu_queues.SPARE} stay free for the desktop)")
    if failed:
        print(f"The GPU has failed since the start, so nothing gets a turn until a restart: {failed}")
    return 0


def main(argv):
    if argv[:1] == ["log"]:
        p = argparse.ArgumentParser(prog="nightdrive gpu log", description="The last turns on the GPU, and its timeouts")
        p.add_argument("most", nargs="?", type=int, default=gpu_history.SHOWN, metavar="N")
        p.add_argument("--json", action="store_true")
        a = p.parse_args(argv[1:])
        return gpu_history.show(a.most, a.json)
    if argv[:1] != ["run"]:
        p = argparse.ArgumentParser(prog="nightdrive gpu", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        p.add_argument("--json", action="store_true")
        return status(p.parse_args(argv).json)
    p = argparse.ArgumentParser(prog="nightdrive gpu run")
    p.add_argument("--light", action="store_true", help="shares the GPU with another light one")
    p.add_argument("--load", action="store_true", help="waits until the load is under the core count too")
    p.add_argument("--in-sandbox", action="store_true", help="works in a sandbox that is up, so it needs no more of the GPU's queues")
    p.add_argument("cmd", nargs="+", metavar="CMD")
    a = p.parse_args(argv[1:])
    try:
        return run(a.cmd, "light" if a.light else "heavy", a.load, 0 if a.in_sandbox else None)
    except NoTurn as e:
        say(f"nightdrive gpu: {e}")
        return NO_TURN
    except KeyboardInterrupt:
        return 130
    except OSError as e:
        say(f"nightdrive gpu: {e}")
        return 127


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
