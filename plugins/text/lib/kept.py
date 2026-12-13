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
has its window's process (owner), and is free again once that has ended: the kit's drafts.py, which has the files.

Only the user can read them (0700, 0600): the text may be a private file's (an .env, an ssh config).
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "kit"))
from drafts import Drafts, owner_of, state_dir  # noqa: E402

DRAFTS = Drafts(state_dir("text", "unsaved"), lambda entry: isinstance(entry.get("text"), str))


def told(entries):
    print(json.dumps([{**{k: v for k, v in e.items() if k != "owner"}, "id": n} for n, e in entries]))


def main(args):
    args, owner = owner_of(args)
    if args == ["keep"]:
        entries = json.loads(sys.stdin.buffer.read().decode("utf-8"))   # cut short, it fails and nothing is replaced
        with DRAFTS.locked():
            for k in entries:
                if k.get("path") or k.get("untitled"):
                    DRAFTS.keep(k.get("id"), {key: v for key, v in k.items() if key != "id"}, owner)
    elif args == ["take"]:
        told(DRAFTS.take(owner))
    elif args == ["list"]:
        told(DRAFTS.kept())
    elif args[:1] == ["drop"]:
        with DRAFTS.locked():
            DRAFTS.drop(args[1:])
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main(sys.argv[1:])
