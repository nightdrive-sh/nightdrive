"""The commands of `photos` that change the library (acts.py does it), for a terminal and, with --stdin, for the window"""
import os
import sys

import acts
import library
import query
from common import fresh, in_library


def _files(source, args):
    """What a command is about: the paths given, from anywhere, or the window's own on stdin"""
    if args.stdin:
        return acts.given(sys.stdin.buffer)
    if not args.files:
        raise library.LibraryError(f"Which photos? photos {args.cmd} FILE…")
    out = []
    for f in args.files:
        # A bare name is the Trash's for restore and delete; a path means the file it leads to, never another of its name
        out.append(f"{library.TRASH}/{f}" if args.trashed and os.sep not in f else in_library(source, f))
    return out


def _many(n):
    return "1 photo" if n == 1 else f"{n} photos"


def _told(words):
    """The answer in a terminal: what was done, and each that couldn't be"""
    def show(got):
        print(words(got))
        for f in got["failed"]:
            print(f"photos: {f['file']}: {f['why']}", file=sys.stderr)
    return show


def cmd_trash(db, source, args):
    if args.stdin or args.files:
        got = acts.put(db, source, _files(source, args))
        return got, _told(lambda g: f"{_many(len(g['done']))} moved to the Trash")
    pending = fresh(db, source, args)

    def show(got):
        for p in got["photos"]:
            print(f"{p['left']:>3} days  {os.path.basename(p['file'])}  ({p['from'] or 'no folder known'})")
    return {**query.trashed(db, source), "pending": pending or 0}, show


def cmd_restore(db, source, args):
    got = acts.restore(db, source, _files(source, args))
    return got, _told(lambda g: "\n".join(now for _, now in g["done"]) or "Nothing restored")


def cmd_delete(db, source, args):
    return acts.delete(db, source, _files(source, args)), _told(lambda g: f"{_many(len(g['done']))} deleted for good")


def cmd_purge(db, source, _args):
    return acts.purge(db, source), _told(lambda g: f"{_many(len(g['done']))} deleted for good")


def cmd_move(db, source, args):
    if args.back:
        both = _files(source, args)
        return acts.back(db, source, list(zip(both[::2], both[1::2]))), _told(lambda g: f"{_many(len(g['done']))} moved back")
    if args.to is None:
        raise library.LibraryError("Where to? photos move --to FOLDER FILE…")
    to = args.to if args.stdin else in_library(source, args.to)
    got = acts.move(db, source, _files(source, args), to, args.new)
    return got, _told(lambda g: f"{_many(len(g['done']))} moved to {g['folder'] or 'the library, in no folder'}")


def cmd_mkdir(db, source, args):
    made = acts.new_folder(db, source, args.folder if args.window else in_library(source, args.folder))
    return {"folder": made}, lambda g: print(os.path.join(source.root, g["folder"]))


def cmd_hide(db, source, args):
    fresh(db, source, args)
    folder, on = args.folder if args.window else in_library(source, args.folder), args.cmd == "hide"
    # One that has gone from the disk can still be taken off the list
    if on and not query.is_folder(db, folder):
        raise library.LibraryError(f"There is no folder {folder} in {source.root}.")
    acts.hide(db, folder, on)
    return {"folder": folder, "hidden": on}, lambda g: print(
        f"{folder} is hidden from the timeline" if on else f"{folder} is on the timeline")


def cmd_wallpaper(db, source, args):
    fresh(db, source, args)
    got = acts.wallpaper(db, source, _files(source, args))
    return got, _told(lambda g: "\n".join(now for _, now in g["done"]) or "Nothing new in Wallpapers")


FILES = {"trash": cmd_trash, "restore": cmd_restore, "delete": cmd_delete, "move": cmd_move, "wallpaper": cmd_wallpaper}
FOLDER = {"mkdir": cmd_mkdir, "hide": cmd_hide, "unhide": cmd_hide}


def add(sub):
    for name, run in {**FILES, **FOLDER, "purge": cmd_purge}.items():
        s = sub.add_parser(name)
        s.set_defaults(run=run, trashed=name in ("restore", "delete"))
        s.add_argument("--json", action="store_true")
        s.add_argument("--cached", action="store_true")
        if name in FILES:
            s.add_argument("files", nargs="*")
            s.add_argument("--stdin", action="store_true")
        if name in FOLDER:
            s.add_argument("folder")
            s.add_argument("--window", action="store_true")     # a path in the library as it is, not from a terminal's folder
        if name == "move":
            s.add_argument("--to")
            s.add_argument("--new", action="store_true")
            s.add_argument("--back", action="store_true")
