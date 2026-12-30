#!/usr/bin/env python3
"""`files pick`: Files' Open window (pickrun.Picker, the same the portal opens) for Nightdrive's own apps, straight from a
shell without the portal. So it is Files' window whether or not `files picker on` is set, and with no D-Bus round trip.

    files pick [--folder] [--multiple] [--title T] [--accept LABEL] [--json] [START]

START is shown picked in its folder (the one there is now, so the button keeps it); one that ends in / opens inside, as
zenity's --filename does. --folder asks for a folder: the button takes the picked folder, else the one on show
(PickBar.open); ⏎ goes into a picked one, and with none picked takes the one on show. The answer is the paths, one a
line, exit 0; Esc or closing the window is exit 1 with nothing out; a picker that didn't come up (no Quickshell, no
display) exit 2, so the caller can ask its own way. --json gives {"paths": […]} or {"cancel": true} on stdout.
"""
import argparse
import json
import os
import sys

import gi
gi.require_version("GLib", "2.0")
from gi.repository import GLib  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pickrun  # noqa: E402


def start_of(start):
    """(folder, picked) to open in for START: a path in its folder, picked; one ending in / inside, nothing picked. A
    path that isn't there opens the nearest folder above it that is."""
    if not start:
        return "", ""
    inside = start.endswith("/")
    p = os.path.abspath(os.path.expanduser(start))
    if inside and os.path.isdir(p):
        return p, ""
    if os.path.exists(p) and p != "/":
        return os.path.dirname(p), p
    while p != "/" and not os.path.isdir(p):
        p = os.path.dirname(p)
    return p, ""


def request_of(args):
    """The picker's request.json (portal.request_of's shape) from the command's arguments."""
    folder, select = start_of(args.start)
    return {
        "mode": "open",
        "title": args.title or ("Choose a folder" if args.folder else "Open"),
        "accept": args.accept or ("Choose" if args.folder else ""),
        "multiple": args.multiple,
        "directory": args.folder,
        "name": "", "file": "", "files": [], "filters": [],
        "folder": folder,
        "select": select,
        "app": "nightdrive",
    }


def main(argv=None):
    p = argparse.ArgumentParser(prog="files pick", description="Files' Open window: a file or a folder picked.")
    p.add_argument("--folder", action="store_true", help="pick a folder, not a file")
    p.add_argument("--multiple", action="store_true", help="more than one may be picked")
    p.add_argument("--title", default="")
    p.add_argument("--accept", default="", help="the button's word (Open, or Choose with --folder)")
    p.add_argument("--json", action="store_true")
    p.add_argument("start", nargs="?", default="", help="the folder it opens in (the sidebar's first, else)")
    args = p.parse_args(argv)

    # The answer alone goes to stdout: the picker's Quickshell, which inherits it, logs there, so it gets stderr
    answers = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)

    loop = GLib.MainLoop()
    out = {}

    def done(answer):
        out["answer"] = answer
        loop.quit()

    pickrun.Picker(request_of(args), done).start()
    if "answer" not in out:          # start() may answer at once, when qs can't be started
        loop.run()
    answer = out["answer"]
    if answer is None:
        print("files pick: Files' window didn't come up.", file=sys.stderr)
        return 2
    paths = [] if answer.get("cancel") else answer.get("paths") or []
    if args.json:
        print(json.dumps({"paths": paths} if paths else {"cancel": True}), file=answers)
    else:
        for path in paths:
            print(path, file=answers)
    answers.flush()
    return 0 if paths else 1


if __name__ == "__main__":
    sys.exit(main())
