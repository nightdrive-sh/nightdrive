"""rules.json on disk: read, locked and written so that nothing in it is lost (#4686). rules_store.py has what a rule is.

The docs say where the file is, so people edit it by hand, and a reminder or a wait is written to it at any moment
after. So a write never replaces what it couldn't read:
- not JSON, or JSON of another shape: the file is kept beside it as rules.json.broken-TIME as the next write comes, and
  a notification says so. Only a write does it: a read in the middle of someone's editing leaves the file alone.
- not readable (permissions, a disk's error): Unreadable, and nothing is written.
- an entry without an id, or not an object: no command can act on it, so locked() doesn't give it, and write()
  puts it back.
"""
import contextlib, fcntl, json, os, shutil, subprocess, sys, time


class Unreadable(OSError):
    """The file is there but can't be read: whatever is in it, nothing may be written over it."""


class Rules(list):
    """The file's rules to change in place, with what a write must not lose."""
    odd = ()           # entries without an id, written back as they are
    broken = None      # why the file couldn't be parsed: the next write keeps it aside first
    aside = None       # where that write kept it


def parse(p):
    """(the file's list as it is, unchecked; None, or why it couldn't be parsed). A missing file is no rules."""
    try:
        with open(p) as f:
            doc = json.load(f)
    except FileNotFoundError:
        return [], None
    except OSError as e:
        raise Unreadable(f"{p} can't be read: {e.strerror or e}") from e
    except (ValueError, RecursionError) as e:
        return [], f"not JSON: {e}"
    if doc == {}:
        return [], None
    if not isinstance(doc, dict) or not isinstance(doc.get("rules"), list):
        return [], 'not {"rules": [...]}'
    return doc["rules"], None


def has_id(r):
    return isinstance(r, dict) and bool(r.get("id"))


@contextlib.contextmanager
def locked(p):
    """The rules in file p as a list to change in place, written back atomically if it changed."""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    aside = hub = None
    with open(p + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        every, broken = parse(p)
        rules = Rules(r for r in every if has_id(r))
        rules.odd, rules.broken = [r for r in every if not has_id(r)], broken
        before = json.dumps(rules)
        yield rules
        if json.dumps(rules) != before:
            write(p, rules)
            hub = hub_copy(p, rules)
        if broken and not rules.broken:
            aside = rules.aside
    if hub:
        hub.kick()                  # after the lock, as the notification: nothing waits for a sync
    if aside:
        tell(p, broken, aside)      # after the lock: nothing waits for a notification


def hub_copy(p, rules):
    """The reminders among them on the Hub too, where its service is on (remind_hub.py, #5733): under the caller's lock,
    so that a slower writer never puts back one cancelled meanwhile → remind_hub when it has something to send."""
    if os.path.basename(p) != "rules.json":
        return None
    try:
        import remind_hub
        return remind_hub if remind_hub.written(p, rules) else None
    except Exception as e:      # noqa: BLE001: the rules are written, and that is what counts
        print(f"rules: the Hub's copy: {e!r}", file=sys.stderr, flush=True)
        return None


def write(p, rules):
    """The file written whole, atomically: the caller holds its lock (locked)."""
    tmp = p + ".tmp"
    with open(tmp, "w", errors="replace") as f:      # a lone surrogate in one rule mustn't stop every write (wire.clean)
        json.dump({"rules": [*rules, *getattr(rules, "odd", ())]}, f, ensure_ascii=False, indent=1)
    if getattr(rules, "broken", None):
        rules.aside = set_aside(p)       # an error here leaves the file as it was, nothing written over it
        rules.broken = None
    os.replace(tmp, p)


def set_aside(p):
    """A second name for file p, which os.replace then leaves alone → its path."""
    base = p + ".broken-" + time.strftime("%Y%m%d-%H%M%S")
    for i in range(1, 100):
        to = base + (f"-{i}" if i > 1 else "")
        if os.path.lexists(to):
            continue
        try:
            os.link(p, to)
        except FileExistsError:
            continue
        except OSError:            # a file system without hard links
            shutil.copy2(p, to)
        return to
    raise FileExistsError(f"{base}: too many already")


def tell(p, why, aside):
    """That a broken file was set aside: on stderr (the journal, or the command's terminal) and in a notification, as
    what wrote the file may be a timer or the bus, whose stderr nobody reads."""
    import actions
    name = os.path.basename(p)
    lost = "The rules and reminders in it don't run. " if name == "rules.json" else ""
    print(f"rules: {p} is {why}. Kept as {aside}; a new one was started", file=sys.stderr, flush=True)
    try:
        subprocess.Popen(actions.notify_argv(
            f"{name} couldn't be read",
            f"{lost}It is kept as {aside}: fix it and put it back.\n{why}"[:500],
            "lucide:zap-off", pinned=True), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass
