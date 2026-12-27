"""The changes under way, as files any Files window reads (#6172). A copy, move, compress, extract … runs in a session of
its own (cli.py's detached) and outlives the window that began it, whose row, Stop and Undo went with it. So the one at
work keeps a record of itself in ~/.local/state/nightdrive/files/running/ID.json: what it is, how far, and once it is
over with nobody left to read it, the result with its undo. Files' windows follow the records (cli.py jobs, Running.qml).

- One over in a moment leaves nothing: the first record comes after a second, the next ones a second apart.
- A result its own window read is told there, and the record goes. Only one nobody read stays (end), until a Files
  window takes it (unlinks it, so one tells it), for a day at most.
- A record whose process is gone without an end (killed, a power cut) is told as cut short. A process is known by its
  start time and the boot as well as its number, which another may have by then.
"""
import json, os, re, signal, sys, threading, time
from pathlib import Path

LABELS = {"copy": "Copying", "move": "Moving", "drop": "Moving", "compress": "Compressing", "extract": "Extracting",
          "extract-members": "Extracting", "version-restore": "Restoring", "offer-accept": "Converting", "move-back": "Moving back"}
EVERY = 1.0                  # s between a record's writes
YOUNG = 2.0                  # s: one younger than this isn't told of, as in its own window (OpRun's showAfter)
LOOK = 0.5                   # s between follow's looks
LINGER = 3.0                 # s follow waits for a first record: a copy just begun has none yet
CLAIM = 6.0                  # s one over waits for a window to take its result: Files may be loading again
KEEP = 24 * 3600             # s a result waits for the next window
ID = re.compile(r"\d+-\d+\Z")


def folder():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return Path(base) / "nightdrive/files/running"


def _folder(paths):
    """The folder they are all in, "" when they come from many"""
    parents = {os.path.dirname(p) for p in paths}
    return parents.pop() if len(parents) == 1 else ""


def about(a):
    """What the row says it is of, from cli.py's arguments: OpJob.qml's about"""
    v = a.verb
    if v == "offer-accept":
        return {"what": "pictures", "count": "pictures"}
    if v == "version-restore":
        return {"what": os.path.basename(a.path), "at": os.path.dirname(a.path)}
    if v == "extract":
        return {"what": os.path.basename(a.archive), "at": os.path.abspath(a.into or os.path.dirname(a.archive))}
    if v == "extract-members":
        return {"to": os.path.abspath(a.into), "from": a.archive}
    if v == "move-back":                       # NEW OLD …: as Ops.qml's undo says it
        new, old = a.paths[::2], a.paths[1::2]
        out = {"from": _folder(new), "to": _folder(old)}
        return out if out["to"] else {**out, "what": f"{len(new)} items"}
    out = {"from": _folder(a.paths)}
    if v == "compress":
        return {**out, "what": a.name, "at": os.path.abspath(a.into)}
    return {**out, "to": os.path.abspath(a.into)}


def _boot():
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""


def _start(pid):
    """When the process pid began, in the kernel's ticks since boot; "" when there is none (or only its zombie)"""
    try:
        fields = Path(f"/proc/{pid}/stat").read_bytes().rpartition(b")")[2].split()
    except OSError:
        return ""
    return "" if fields[0] == b"Z" else fields[19].decode()


def alive(rec):
    return rec.get("boot") == _boot() and bool(rec.get("start")) and _start(rec["pid"]) == rec["start"]


def _write(path, rec):
    """rec whole at path, or False (a full disk): beside it first, so that no one reads half of one"""
    part = path.with_suffix(".part")
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(rec, f)                  # ASCII: a name that isn't UTF-8 stays whole (cli.py)
        os.replace(part, path)
        return True
    except OSError:
        return False


def _read(path):
    try:
        rec = json.loads(path.read_text())
        return rec if isinstance(rec, dict) and isinstance(rec.get("pid"), int) else None
    except (OSError, ValueError):
        return None


def _unlink(path):
    """Whether it was this one that took it away"""
    path.with_suffix(".part").unlink(missing_ok=True)
    try:
        path.unlink()
        return True
    except OSError:
        return False


class Job:
    """This process's own record. by: the helper its window started, which knows its own row by it."""

    def __init__(self, a, by):
        pid, now = os.getpid(), time.time()
        self.rec = {"id": f"{int(now * 1000)}-{pid}", "pid": pid, "start": _start(pid), "boot": _boot(), "by": by,
                    "began": now, "verb": a.verb, "label": LABELS[a.verb], "about": about(a), "done": 0, "total": 0, "name": ""}
        self.path = folder() / (self.rec["id"] + ".json")
        self.gate, self.over = threading.Lock(), threading.Event()
        threading.Thread(target=self._keep, daemon=True).start()

    def _keep(self):
        # A thread of its own: the count of a big folder's files, or a drive that stands still, tells nothing for long
        last = None
        while not self.over.wait(EVERY):
            with self.gate:
                if not self.over.is_set() and self.rec != last and _write(self.path, self.rec):
                    last = dict(self.rec)

    def tell(self, done, total, name, label=""):
        with self.gate:                        # a write goes through the record's keys meanwhile
            self.rec.update(done=done, total=total, name=name, label=label or self.rec["label"])

    def drop(self):
        """Its window has the result: nothing is left to tell"""
        with self.gate:
            self.over.set()
            _unlink(self.path)

    def end(self, result, why):
        """The result, or why there is none, left for the next window to read; False when it couldn't be written:
        then no record stays, as one without its end would be told as cut short"""
        with self.gate:
            self.over.set()
            if _write(self.path, {**self.rec, "ended": time.time(), "result": result, "why": why}):
                return True
            _unlink(self.path)
            return False

    def claimed(self, wait=CLAIM):
        """Whether a window took the result within wait"""
        until = time.monotonic() + wait
        while self.path.exists():
            if time.monotonic() >= until:
                return False
            time.sleep(0.1)
        return True


def forget(pid):
    """The record of the process pid, killed, gone: its own window tells of it"""
    for path in folder().glob(f"*-{pid}.json"):
        _unlink(path)


def _cut_short(rec):
    to, what = rec["about"].get("to"), rec["about"].get("what", "")
    return (f"{rec['label']} {'to ' + (os.path.basename(to) or to) if to else what} was cut short"
            + (": not all of it is there" if to else ""))


def look():
    """(those under way, those over, taken by this look), oldest first; those that failed last, as one message takes
    the place of the one before it"""
    running, over = [], []
    for path in folder().glob("*.json"):
        rec = _read(path)
        if rec is None:
            continue
        if "ended" not in rec and not alive(rec):
            rec = _read(path)                  # it may have ended since it was read
            if rec is None:
                continue
            if "ended" not in rec:
                rec.update(ended=time.time(), result=None, why=_cut_short(rec))
        if "ended" not in rec:
            running.append(rec)
        elif _unlink(path) and time.time() - rec["ended"] < KEEP:
            over.append(rec)
    return (sorted(running, key=lambda r: r["began"]),
            sorted(over, key=lambda r: (bool(r["why"]), r["began"])))


def follow():
    """The records for Files' windows, a line each time they change, until there are none: {"jobs": [those under way]}
    and {"ended": [those over, for a window to tell]}"""
    began, parent, told = time.monotonic(), os.getppid(), []
    while True:
        running, over = look()
        shown = [r for r in running if time.time() - r["began"] >= YOUNG]
        try:
            if shown != told:
                print(json.dumps({"jobs": shown}), flush=True)
                told = shown
            if over:
                print(json.dumps({"ended": over}), flush=True)
        except BrokenPipeError:                # Files went meanwhile: the next one tells them
            for rec in over:
                _write(folder() / (rec["id"] + ".json"), rec)
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            return
        if not running and time.monotonic() - began >= LINGER:
            return
        time.sleep(LOOK)
        if os.getppid() != parent:             # Files crashed: nobody reads
            return


def stop(jid):
    """The Stop of a row whose window isn't the one that began it: SIGTERM, as that one's sends"""
    rec = _read(folder() / (jid + ".json")) if ID.match(jid) else None
    if not rec or "ended" in rec or not alive(rec):
        return {"stopped": False}
    os.kill(rec["pid"], signal.SIGTERM)
    return {"stopped": True}
