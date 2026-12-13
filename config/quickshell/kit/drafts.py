#!/usr/bin/env python3
"""What is written and not yet saved or sent, kept on disk so that nothing that ends a window loses it: a close, a crash,
a kill, a power cut (#5045, #5048). Part of the apps' kit: AppDraft.qml runs it for an app's forms and message fields,
and Text's lib/kept.py keeps its unsaved files with the same Drafts.

  drafts.py NAME keep ID [--owner PID] [--over ID…]   stdin's JSON value kept as NAME's draft ID, whole or not at all;
                                                      those it was put together from (--over) go once it is on disk
  drafts.py NAME take --owner PID                     a JSON list [{id, value, mine}] of NAME's that no other window has
                                                      open, now PID's, the last kept last; mine: they were PID's already
  drafts.py NAME list                                 every one kept, as the same list; changes nothing
  drafts.py NAME drop ID…                             those forgotten: saved, sent, or thrown away by the user

They are in ~/.local/state/nightdrive/drafts/NAME. A draft stays there for as long as it isn't saved, in an open window
too: dropped as it opened, it was nowhere until the window closed. So that two windows (an app's, and one Tried from a
worktree) don't both open the same one, each has its window's process (owner), and is free again once that has ended.

Only the user can read them (0700, 0600): what is written may be private.
"""
import contextlib
import fcntl
import json
import os
import re
import sys
import uuid


def state_dir(*parts):
    return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "nightdrive", *parts)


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


class Drafts:
    """A folder of drafts, each a JSON object in a file of its own. whole(entry): whether one read back is one."""

    def __init__(self, folder, whole):
        self.folder = folder
        self.whole = whole

    @contextlib.contextmanager
    def locked(self):
        """One change at a time: two windows starting together would both see a draft free."""
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        os.chmod(self.folder, 0o700)        # one made before #4771 was open to others
        fd = os.open(os.path.join(self.folder, ".lock"), os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def write(self, name, entry):
        path = os.path.join(self.folder, name)
        fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(fd, 0o600)            # a .tmp left by a crash keeps the mode it had
            json.dump(entry, f)
            f.flush()
            os.fsync(fd)                    # or a power cut could leave the new name with nothing in it
        os.replace(path + ".tmp", path)
        self.settle()

    def settle(self):
        """The folder's names on the disk itself: a power cut brings back neither an older text nor a dropped one"""
        fd = os.open(self.folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def read(self, name):
        try:
            with open(os.path.join(self.folder, name), encoding="utf-8") as f:
                entry = json.load(f)
        except (OSError, ValueError):
            return None
        return entry if isinstance(entry, dict) and self.whole(entry) else None

    def keep(self, name, entry, owner):
        """entry as name's (a new name without one), owner's; in locked()"""
        name = name if valid(name) else uuid.uuid4().hex + ".json"
        old = self.read(name)
        # A window killed as it kept this, the next one having it open by now: beside it, as either may be the newer
        if old and held(old) and old["owner"] != owner:
            name = uuid.uuid4().hex + ".json"
        self.write(name, {**entry, "owner": owner})

    def kept(self):
        """[(name, entry)], the last kept last"""
        found = []
        for n in os.listdir(self.folder) if os.path.isdir(self.folder) else []:
            entry = self.read(n) if valid(n) else None
            if entry:
                with contextlib.suppress(FileNotFoundError):
                    found.append((os.stat(os.path.join(self.folder, n)).st_mtime_ns, n, entry))
        return [(n, entry) for _, n, entry in sorted(found, key=lambda f: f[:2])]

    def take(self, owner):
        """Those no other window has open, owner's from here on; each as it was, with the owner it had"""
        if not os.path.isdir(self.folder):
            return []
        out = []
        with self.locked():
            for n in os.listdir(self.folder):
                if n.endswith(".tmp"):      # half written when its keeper was killed: the one before it is whole
                    os.remove(os.path.join(self.folder, n))
            for n, entry in self.kept():
                if entry.get("owner") != owner:
                    if held(entry):
                        continue
                    with contextlib.suppress(OSError):      # a full disk: shown all the same, not hidden
                        self.write(n, {**entry, "owner": owner})
                out.append((n, entry))
        return out

    def drop(self, names):
        """In locked()"""
        for n in filter(valid, names):
            with contextlib.suppress(FileNotFoundError):
                os.remove(os.path.join(self.folder, n))
        self.settle()


def owner_of(args):
    """args without --owner PID, and that process ("" when it has ended already: free for the next)"""
    if "--owner" not in args[:-1]:
        return args, ""
    i = args.index("--owner")
    return args[:i] + args[i + 2:], process(args[i + 1])


def main(args):
    args, owner = owner_of(args)
    if len(args) < 2 or not re.fullmatch(r"[a-z][a-z0-9-]*", args[0]):
        sys.exit(__doc__.strip())
    drafts = Drafts(state_dir("drafts", args[0]), lambda entry: entry.get("value") is not None)
    command, rest = args[1], args[2:]
    if command == "keep" and rest and (len(rest) == 1 or rest[1] == "--over"):
        value = json.loads(sys.stdin.buffer.read().decode("utf-8"))     # cut short, it fails and nothing is replaced
        with drafts.locked():
            drafts.keep(rest[0], {"value": value}, owner)
            drafts.drop(n for n in rest[2:] if n != rest[0])
    elif command in ("take", "list") and not rest:
        entries = drafts.take(owner) if command == "take" else drafts.kept()
        print(json.dumps([{"id": n, "value": e["value"], "mine": bool(owner) and e.get("owner") == owner}
                          for n, e in entries]))
    elif command == "drop":
        with drafts.locked():
            drafts.drop(rest)
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main(sys.argv[1:])
