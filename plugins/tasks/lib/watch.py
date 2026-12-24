#!/usr/bin/env python3
"""Prints a line each time the tasks' folder changes, for the Tasks window to read its lists again (app/shell.qml).

A sync (`nightdrive hub sync`), Claude's tools and `tasks` in a terminal all write the vdir behind the window's back;
before this, the window saw their changes only on its once-a-minute read. The kit's folderwatch.py does the watching.

- The whole tree: the folder itself (lists made or removed), each list's folder (tasks written, which store.write
  does as a rename of a hidden temporary) and each task's attachments' folder in it. A list or an attachments' folder
  made later is watched from then on.
- A burst (a sync writing fifty tasks) is one line, printed once the folder has been quiet for QUIET seconds.
- The folder not there yet (no task ever added): its parent is watched until it is made.
- It ends with the window: the kernel sends it SIGTERM when its parent dies (PR_SET_PDEATHSIG), and a closed stdout
  ends it on the next print.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # also under python3 -I, which leaves it out
sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/quickshell/kit"))
import folderwatch  # noqa: E402
import store  # noqa: E402

QUIET = 0.3     # seconds without events before a burst is reported


def names(folder):
    """What is in a folder; nothing in one that can't be read or went meanwhile, so the others are still watched."""
    try:
        return os.listdir(folder)
    except OSError:
        return []


class Watcher(folderwatch.Tree):
    """The root, its lists and their tasks' attachments"""

    def folders(self):
        yield self.root
        for name in names(self.root):
            p = os.path.join(self.root, name)
            if os.path.isdir(p) and not name.startswith("."):
                yield p
                # A task's attachments (attach.py, #3894): one added by Claude or a sync shows on its page
                for sub in names(p):
                    if sub.endswith(".files") and os.path.isdir(os.path.join(p, sub)):
                        yield os.path.join(p, sub)


def main():
    folderwatch.end_with_parent()
    w = Watcher(store.DATA)
    whole = w.setup()
    pending = False
    while True:
        evs = w.events(QUIET if pending else None)
        if not evs:
            if pending:
                print("changed", flush=True)    # BrokenPipeError when the window has gone: the end
                pending = False
            continue
        rescan = False
        for path, name, mask in evs:
            if not whole:
                # Only the folder on the way to the root counts: ~/.local/share sees plenty of other writes
                rescan = rescan or name == w.toward
                continue
            if mask & folderwatch.IGNORED:
                continue
            if mask & folderwatch.ISDIR or path == w.root and not name:
                rescan = True       # a list made or removed, the root moved: watch the tree as it is now
            if folderwatch.relevant(name):
                pending = True
        if rescan:
            was = whole
            whole = w.setup()
            pending = pending or (whole and not was)


if __name__ == "__main__":
    try:
        main()
    except (BrokenPipeError, KeyboardInterrupt):
        sys.exit(0)
