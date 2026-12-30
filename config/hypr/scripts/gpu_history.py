"""The log of the GPU's turns (#5983): who asked for one, had it and gave it back and how, to be read after a hang.

A JSON line for each event, on the disk before the program goes on, as a hang may take the machine down:

  asked    id, kind, who it is (gpu_who.about), its start and the boot; inside: it runs in another's turn
  started  id
  handed   id, the pid that holds it from here on (testwin's keeper)
  ended    id, how (`outcome`, or lost: its program was gone without a word), written by the program itself or for a lost
           one by the next to ask
  timeout  the kernel said the GPU timed out: who had the turn, who waited, who had the GPU open (gpu_timeout.py)
  fault    what the kernel told of it, a moment later

In ~/.local/state/nightdrive/gpu-turns.jsonl, for the user alone as commands may tell much; past KEPT it becomes .1, and
the .1 before it goes. The log never stops a turn: what can't be written is left out.
"""
import fcntl
import json
import os
import signal
import sys
import time

import gpu_who

# A folder a test gives instead of the machine: gpu_turn.py
TEST = "NIGHTDRIVE_GPU_TEST"
# "<id> <file>" for testwin's keeper, which ends the turn testwin took, in a home of its own
HANDED = "NIGHTDRIVE_GPU_TURN_LOG"
KEPT = 1_000_000        # bytes
SHOWN = 20              # turns `gpu log` prints
BEFORE = 120            # s before a timeout in which a turn that ended is told with it


def file():
    if os.environ.get(TEST):
        return os.path.join(os.environ[TEST], "gpu-turns.jsonl")
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(state, "nightdrive", "gpu-turns.jsonl")


def boot():
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def opened(path):
    """The log, locked: another may have made it the .1 while this waited for the lock."""
    while True:
        fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            if os.fstat(fd).st_size <= KEPT and os.path.samestat(os.fstat(fd), os.stat(path)):
                return fd
            if os.path.samestat(os.fstat(fd), os.stat(path)):
                os.replace(path, path + ".1")
        except FileNotFoundError:
            pass
        except BaseException:
            os.close(fd)
            raise
        os.close(fd)


def write(event, turn="", path=None, **more):
    path = path or file()
    line = json.dumps({"t": round(time.time(), 3), "event": event, **({"id": turn} if turn else {}), **more},
                      ensure_ascii=False) + "\n"
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        fd = opened(path)
        try:
            size = os.fstat(fd).st_size
            # After a line the machine's going down cut short, this one would be lost with it
            cut = size and os.pread(fd, 1, size - 1) != b"\n"
            os.write(fd, (b"\n" if cut else b"") + line.encode(errors="replace"))
            fcntl.flock(fd, fcntl.LOCK_UN)      # the disk may be slow: nobody waits for it but this one
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError as e:
        try:
            print(f"(the GPU's log isn't written: {e})", file=sys.stderr)
        except OSError:
            pass            # nobody reads it: the turn goes on


def read():
    out = []
    for path in (file() + ".1", file()):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except OSError:
            continue
        for line in lines:
            try:
                r = json.loads(line)
                if isinstance(r, dict) and "event" in r and "t" in r:
                    out.append(r)
            except ValueError:
                pass        # cut short by the machine going down
    return out


# A turn's own lines

def ask(kind, inside):
    """The new turn's id."""
    pid = os.getpid()
    turn = f"{time.time_ns():x}-{pid}"
    sweep()
    write("asked", turn, kind=kind, who=gpu_who.about(pid), began=gpu_who.began(pid), boot=boot(),
          **({"inside": True} if inside else {}))
    return turn


def outcome(code, asked=None, killed="", stuck=""):
    """How a program ended, from Popen's code (below 0: a signal's). asked: {signal, by} of the first signal it was asked
    to end with, through the one that held its turn; killed: why it was ended with SIGKILL after that; stuck: why gpu_stuck.py
    ended it."""
    how = {"code": code} if code >= 0 else {"signal": name(-code)}
    return {**how, **({"asked": asked} if asked else {}), **({"killed": killed} if killed else {}),
            **({"stuck": stuck} if stuck else {})}


def name(number):
    try:
        return signal.Signals(number).name
    except ValueError:
        return f"signal {number}"


def turns(records):
    """{id: the turn}: its asked line with started, handed, ended (times) and how, as far as they are known."""
    out = {}
    for r in records:
        if r["event"] == "asked":
            out[r["id"]] = {**r, "asked": r["t"]}
        elif (t := out.get(r.get("id"))) is None:
            continue
        elif r["event"] == "started":
            t["started"] = r["t"]
        elif r["event"] == "handed":
            t.update(holder=r["pid"], began=r["began"])
        elif r["event"] == "ended" and "ended" not in t:      # a sweep's may come after the program's own
            t.update(ended=r["t"], how=r.get("how", {}))
    return out


def lives(t, now):
    return t.get("boot") == now and gpu_who.began(t.get("holder", t["who"]["pid"])) == t.get("began") != 0


def sweep():
    """An end for the turns whose program went without one: it was killed, or the machine went down."""
    now = boot()
    for i, t in turns(read()).items():
        if "ended" not in t and not lives(t, now):
            write("ended", i, how={"lost": "killed" if t.get("boot") == now else "boot"})


# Reading it

def span(s):
    s = round(s)
    return f"{s} s" if s < 60 else f"{s // 60} min {s % 60} s" if s < 3600 else f"{s // 3600} h {s % 3600 // 60} min"


def ending(t, now):
    """How it ended, in words."""
    if "ended" not in t:
        if lives(t, now):
            return "has it now" if "started" in t else "waits"
        t = {**t, "how": {"lost": "killed" if t.get("boot") == now else "boot"}}
    how = t["how"]
    if how.get("lost") and "started" not in t:
        return "never had it: it went while it waited"
    if how.get("lost") == "boot":
        return "no end: the Mac went down or was restarted"
    if how.get("lost"):
        return "no end: its program was killed or crashed" + (
            f", noticed at {time.strftime('%H:%M:%S', time.localtime(t['ended']))}" if "ended" in t else "")
    if "refused" in how:
        return f"got none: {how['refused']}"
    if "stuck" in how:
        return f"stopped as stuck: {how['stuck']}"
    if "signal" in how:
        text = f"ended by {how['signal']}"
    elif "code" in how:
        # A shell gives 128 + the signal that ended its command
        by = f" (128 + {name(how['code'] - 128)})" if 128 < how["code"] < 128 + signal.NSIG else ""
        text = f"exit code {how['code']}{by}"
    else:
        text = how.get("why") or "given back"
    if a := how.get("asked"):
        text += f", asked to with {a['signal']} by {gpu_who.told(a['by'])}"
    elif how.get("signal") and how["signal"] != "SIGINT":
        text += ", sent past its turn's holder (by whom isn't known) or its own crash"
    return text + (f"; killed: {how['killed']}" if how.get("killed") else "")


def clock(t):
    return time.strftime("%m-%d %H:%M:%S", time.localtime(t))


def turn_lines(t, now):
    start, end = t.get("started"), t.get("ended")
    held = span((end or time.time()) - start) if start and (end or lives(t, now)) and "lost" not in t.get("how", {}) else "–"
    if not start:
        held = "no turn"
    waited = f"waited {span(start - t['asked'])}; " if start and start - t["asked"] >= 1 else ""
    return [f"{clock(start or t['asked'])}  {t['kind']}{', inside another turn' if t.get('inside') else ''}  {held}  "
            f"{gpu_who.told(t['who'])}", f"    {waited}{ending(t, now)}"]


def timeout_lines(r, every, now):
    at, fault = r["at"], r.get("fault", {})
    count = f", {fault['times']} times" if fault.get("times", 0) > 1 else ""
    out = [f"{clock(at)}  THE GPU TIMED OUT{count}: {r['line']}"]
    out += [f"    fault: {f}" for f in fault.get("faults", [])]
    if r["t"] - at > 5:
        out.append(f"    (looked at {span(r['t'] - at)} after it)")
    out += [f"    had the turn ({h['kind']}): {gpu_who.told(h)}" for h in r["had"]] or ["    nobody had the turn"]
    out += [f"    waited: {gpu_who.told(w)}" for w in r["waiting"]]
    had = [t for t in every if t.get("started", at + 1) <= at and "ended" in t]
    known = [t for t in had if "lost" not in t["how"]]
    out += [f"    had ended {span(at - t['ended'])} before: {gpu_who.told(t['who'])}: {ending(t, now)}"
            for t in known if 0 <= at - t["ended"] <= BEFORE]
    # One that ends as the GPU stops is noted only after the kernel's line
    out += [f"    ended {span(t['ended'] - at)} after: {gpu_who.told(t['who'])}: {ending(t, now)}"
            for t in known if at < t["ended"] <= at + BEFORE]
    # A killed one's end is only when that was noticed, maybe hours later
    out += [f"    was killed or crashed at some time from {clock(t['started'])} to {clock(t['ended'])}: {gpu_who.told(t['who'])}"
            for t in had if t["how"].get("lost") == "killed" and t["ended"] >= at - BEFORE]
    out += [f"    had the GPU open: {gpu_who.told(u)}" for u in r["users"]]
    if r.get("passed"):
        out.append(f"    with an open file of theirs: {', '.join(r['passed'])}")
    if r.get("unseen"):
        out.append(f"    ({r['unseen']} programs of yours don't let their files be seen)")
    return out


def show(most=SHOWN, as_json=False):
    """The last turns, oldest first, with those that wait or have it now, and the timeouts since the first of the last
    (without any turn: all)."""
    records = read()
    every = list(turns(records).values())
    faults = {r["at"]: r for r in records if r["event"] == "fault"}
    last = every[-most:] if most > 0 else []
    since = last[0]["asked"] if len(last) < len(every) and last else 0
    now = boot()
    last = [t for t in every[:len(every) - len(last)] if "ended" not in t and lives(t, now)] + last
    timeouts = [{**r, "fault": faults.get(r["at"], {})} for r in records if r["event"] == "timeout" and r["at"] >= since]
    if as_json:
        print(json.dumps({"turns": last, "timeouts": timeouts}, ensure_ascii=False))
        return 0
    rows = [(t.get("started") or t["asked"], turn_lines(t, now)) for t in last]
    rows += [(r["at"], timeout_lines(r, every, now)) for r in timeouts]
    for _, lines in sorted(rows, key=lambda r: r[0]):
        print("\n".join(lines))
    if not rows:
        print("No turns on the GPU in the log")
    return 0
