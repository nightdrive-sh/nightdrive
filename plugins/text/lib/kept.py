#!/usr/bin/env python3
"""Text that isn't saved yet, kept on disk so that nothing that ends Text's window loses it (plugins/text): ⌘W, which
closes it before it can ask (Quickshell has no way to refuse a close), a crash, a kill, a power cut. The next window
opens those files again with it, still unsaved.

  kept.py keep [--owner PID]     stdin's JSON list [{id, path, text, base, cursor}] kept: each file's unsaved text, and
                                 base the md5 of the file's text it started from; an untitled one (⌘N, no file yet) has
                                 {untitled: its name, dir, …} instead of path. The same id again replaces it, whole or
                                 not at all; without an id it gets one
  kept.py take --owner PID       a JSON list of those no other window has open, now PID's, the last kept last
  kept.py list                   every one kept, as the same list; changes nothing
  kept.py drop ID…               those forgotten: saved to their file, or thrown away by the user

A draft stays here for as long as it isn't saved, in an open window too (#5045): dropped as it opened, it was nowhere
until the window closed. So that two windows (Text's, and one Tried from a worktree) don't both open the same one, each
has its window's process (owner), and is free again once that has ended.

Only the user can read them (0700, 0600): the text may be a private file's (an .env, an ssh config).
"""
import contextlib
import fcntl
import json
import os
import sys
import uuid

STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "nightdrive", "text",
                     "unsaved")


@contextlib.contextmanager
def locked():
    """The folder, one kept.py at a time: two windows starting together would both see a draft free."""
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    os.chmod(STATE, 0o700)              # one made before #4771 was open to others
    fd = os.open(os.path.join(STATE, ".lock"), os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def process(pid):
    """This process among all there have been, as its number is used again: the number, its start and the boot. ""
    when it has ended, or is only writing its core dump after a crash (Quickshell starts the next one meanwhile)."""
    try:
        with open(f"/proc/{int(pid)}/stat") as f:
            fields = f.read().rpartition(")")[2].split()        # the name before it may have spaces
        with open(f"/proc/{int(pid)}/status") as f:
            dumping = "CoreDumping:\t1" in f.read()
        with open("/proc/sys/kernel/random/boot_id") as f:
            boot = f.read().strip()
    except (OSError, ValueError):
        return ""
    return "" if dumping or fields[0] in "ZX" else f"{int(pid)} {fields[19]} {boot}"


def held(entry):
    """Whether the window that has it open is still there"""
    owner = entry.get("owner") or ""
    return bool(owner) and process(owner.split()[0]) == owner


def valid(name):
    return isinstance(name, str) and name.endswith(".json") and name == os.path.basename(name) and name[0] != "."


def write(name, entry):
    path = os.path.join(STATE, name)
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        os.fchmod(fd, 0o600)            # a .tmp left by a crash keeps the mode it had
        json.dump(entry, f)
        f.flush()
        os.fsync(fd)                    # or a power cut could leave the new name with nothing in it
    os.replace(path + ".tmp", path)
    settle()


def settle():
    """The folder's names on the disk itself: a power cut brings back neither an older text nor a dropped one"""
    folder = os.open(STATE, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


def read(name):
    try:
        with open(os.path.join(STATE, name), encoding="utf-8") as f:
            entry = json.load(f)
    except (OSError, ValueError):
        return None
    return entry if isinstance(entry, dict) and isinstance(entry.get("text"), str) else None


def keep(entry, owner):
    name = entry.get("id") if valid(entry.get("id")) else uuid.uuid4().hex + ".json"
    old = read(name)
    # A window killed as it kept this, the next one having it open by now: beside it, as either may be the newer
    if old and held(old) and old["owner"] != owner:
        name = uuid.uuid4().hex + ".json"
    write(name, {**{k: v for k, v in entry.items() if k != "id"}, "owner": owner})


def kept():
    """[(id, entry)], the last kept last"""
    found = []
    for n in os.listdir(STATE) if os.path.isdir(STATE) else []:
        entry = read(n) if valid(n) else None
        if entry:
            with contextlib.suppress(FileNotFoundError):
                found.append((os.stat(os.path.join(STATE, n)).st_mtime_ns, n, entry))
    return [(n, entry) for _, n, entry in sorted(found, key=lambda f: f[:2])]


def take(owner):
    if not os.path.isdir(STATE):
        return []
    out = []
    with locked():
        for n in os.listdir(STATE):
            if n.endswith(".tmp"):      # half written when its kept.py was killed: the one before it is whole
                os.remove(os.path.join(STATE, n))
        for n, entry in kept():
            if entry.get("owner") != owner:
                if held(entry):
                    continue
                with contextlib.suppress(OSError):      # a full disk: shown all the same, not hidden
                    write(n, {**entry, "owner": owner})
            out.append((n, entry))
    return out


def drop(ids):
    with locked():
        for n in filter(valid, ids):
            with contextlib.suppress(FileNotFoundError):
                os.remove(os.path.join(STATE, n))
        settle()


def told(entries):
    print(json.dumps([{**{k: v for k, v in e.items() if k != "owner"}, "id": n} for n, e in entries]))


def main(args):
    owner = ""
    if args[1:2] == ["--owner"] and len(args) == 3:
        owner = process(args[2])        # "" when the window has ended already: free for the next
        args = args[:1]
    elif args[:1] == ["take"]:
        args = []
    if args == ["keep"]:
        entries = json.loads(sys.stdin.buffer.read().decode("utf-8"))   # cut short, it fails and nothing is replaced
        with locked():
            for k in entries:
                if k.get("path") or k.get("untitled"):
                    keep(k, owner)
    elif args == ["take"]:
        told(take(owner))
    elif args == ["list"]:
        told(kept())
    elif args[:1] == ["drop"]:
        drop(args[1:])
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main(sys.argv[1:])
