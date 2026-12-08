#!/usr/bin/env python3
"""Text that wasn't saved when Text's window was closed, kept for the next time it opens (plugins/text).

⌘W closes the window before the window can ask (Quickshell has no way to refuse a close), so instead of losing what was
written, each unsaved file's text is kept here, and the window opens those files again with it, still unsaved.

  kept.py keep                   stdin's JSON list [{path, text, base, cursor}] kept: each file's unsaved text, and base
                                 the md5 of the file's text it started from; an untitled one (⌘N, no file yet) has
                                 {untitled: its name, dir, …} instead of path
  kept.py list                   every one kept, as a JSON list of the same with each one's id
  kept.py drop ID…               those forgotten: the window has them open now. Not before: the text of one that was
                                 read but not yet shown would be nowhere (#4771)

Only the user can read them (0700, 0600): the text may be a private file's (an .env, an ssh config).
"""
import hashlib
import json
import os
import sys

STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "nightdrive", "text",
                     "unsaved")


def private():
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    os.chmod(STATE, 0o700)              # one made before #4771 was open to others


def keep(entry):
    private()
    # Keyed by the file, or an untitled doc's name, so keeping the same one again replaces it
    key = entry.get("path") or "untitled:" + entry.get("untitled", "")
    name = os.path.join(STATE, hashlib.md5(key.encode()).hexdigest() + ".json")
    fd = os.open(name + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        os.fchmod(fd, 0o600)            # a .tmp left by a crash keeps the mode it had
        json.dump(entry, f)
    os.replace(name + ".tmp", name)


def kept():
    out = []
    if not os.path.isdir(STATE):
        return out
    private()
    for n in sorted(os.listdir(STATE)):
        if not n.endswith(".json"):
            continue
        try:
            with open(os.path.join(STATE, n), encoding="utf-8") as f:
                out.append({**json.load(f), "id": n})
        except (OSError, ValueError, TypeError):
            pass
    return out


def drop(ids):
    for n in ids:
        if n.endswith(".json") and n == os.path.basename(n):
            try:
                os.remove(os.path.join(STATE, n))
            except FileNotFoundError:
                pass


def main(args):
    if args == ["keep"]:
        for k in json.loads(sys.stdin.buffer.read().decode("utf-8")):
            if k.get("path") or k.get("untitled"):
                keep(k)
    elif args == ["list"]:
        print(json.dumps(kept()))
    elif args[:1] == ["drop"]:
        drop(args[1:])
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main(sys.argv[1:])
