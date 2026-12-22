#!/usr/bin/python3 -I
"""The commands `photos` answers in a terminal, and with --json to the window (bin/photos help lists them)."""
import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))     # -I leaves the script's folder out
import index  # noqa: E402
import library  # noqa: E402
import query  # noqa: E402
import thumbs  # noqa: E402
import view  # noqa: E402

BUDGET = 1.5        # s an answer waits for new photos to be read; the rest go on in the background
WAIT = 2            # s it waits for another scan to end


def fresh(db, source, args):
    """The index brought up to date before it answers: a stat a file, and what is new read. What there wasn't time for
    (the first run on a big library) and the missing thumbnails are made in the background. Returns pending"""
    if args.cached:
        return None
    with index.lock("scan", WAIT) as mine:
        pending = index.scan(db, source, BUDGET)["pending"] if mine else index.unread(db, source)
    if (pending or thumbs.missing(db, source)) and os.environ.get("PHOTOS_BACKGROUND") != "0":
        with index.lock("sync", 0) as free:     # one is at it already, and finds these too
            pass
        if free:
            subprocess.Popen([sys.executable, "-I", os.path.realpath(__file__), "sync", "--background"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    return pending


def in_library(source, name):
    """A photo or a folder as its path in the library, given so, or as a path from anywhere"""
    name = name.rstrip("/") if name != "/" else name
    if os.path.isabs(name) or not os.path.lexists(os.path.join(source.root, name)) and os.path.lexists(name):
        # The folder's links are resolved, not the photo's own: a linked photo is known by its place here
        real = os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(name))), os.path.basename(name))
        for p in (os.path.abspath(name), real):
            if library.under(p, source.root):
                return os.path.relpath(p, source.root) if p != source.root else ""
        raise library.LibraryError(f"{name} isn't in {source.root}.")
    name = os.path.normpath(name)
    return "" if name == "." else name


def show_months(got):
    for m in got["months"]:
        print(f"{m['month']}  {m['count']:>6}")
        for p in m.get("photos", ()):
            print(f"  {p['taken'].replace('T', ' ')}  {p['file']}")


def cmd_timeline(db, source, args):
    pending, folder = fresh(db, source, args), None
    if args.cmd == "folder":
        folder = in_library(source, args.folder)
        if not folder or not query.is_folder(db, folder):
            raise library.LibraryError(f"There is no folder {args.folder} in {source.root}.")
    got = query.months(db, source, folder, args.month, args.counts)
    if folder is not None:
        got = {"folder": folder, **got}
    return {**got, "pending": pending or 0}, show_months


def cmd_folders(db, source, args):
    pending = fresh(db, source, args)

    def show(got):
        for f in got["folders"]:
            print(f"{f['count']:>6}  {f['folder']}{'  (hidden)' if f['hidden'] else ''}")
    return {"root": source.root, "timeline": query.months(db, source, counts=True)["count"],
            "folders": query.folders(db), "pending": pending or 0}, show


def cmd_info(db, source, args):
    fresh(db, source, args)
    got = query.info(db, source, in_library(source, args.file))
    if not got:
        raise library.LibraryError(f"{args.file} isn't a photo in {source.root}.")

    def show(p):
        size = f"{p['width']} × {p['height']}" if p["width"] else "unknown"
        for name, value in (("File", p["file"]), ("Taken", p["taken"].replace("T", " ") + (
                "" if p["dated"] == "exif" else "  (the file's time)")), ("Dimensions", size),
                ("Size", f"{p['size'] / 1e6:.1f} MB"), ("Camera", p["camera"] or "–")):
            print(f"{name:<12}{value}")
    return got, show


def cmd_sync(db, source, args):
    if args.background:
        os.nice(10)
    with index.lock("sync", 0 if args.background else None) as mine:
        if not mine:
            return None, None
        got = index.whole(db, source)
        got["thumbs"] = thumbs.fill(db, source, retry=not args.background)
        # What came during the drawing, which may take minutes: an answer that found this at it left it to this
        while any((more := index.whole(db, source)).values()):
            got = {k: n + more.get(k, 0) for k, n in got.items()}
            got["thumbs"] += thumbs.fill(db, source)
        got["broken"] = db.execute("SELECT count(*) FROM photos WHERE broken IS NOT NULL").fetchone()[0]

    def show(g):
        print(f"{g['added']} added, {g['changed']} changed, {g['removed']} removed, {g['thumbs']} thumbnails made")
        if g["broken"]:
            print(f"{g['broken']} can't be read as pictures")
    return got, show


def cmd_thumbs(db, source, args):
    """The thumbnails of the photos a window shows now, ahead of the rest: a JSON line as each is ready"""
    files = [in_library(source, f) for f in args.files]
    line = lambda file, key: print(json.dumps({"file": file, "key": key}), flush=True)     # noqa: E731
    thumbs.make(db, source, thumbs.missing(db, source, files), line)
    return None, None


def cmd_view(db, source, args):
    file = in_library(source, args.file)
    path = view.picture(db, source, file, args.copy)
    if not path:
        raise library.LibraryError(f"{args.file} isn't a photo in {source.root}.")
    return {"file": file, "path": path}, lambda got: print(got["path"])


def cmd_watch(_db, source, _args):
    import follow
    follow.run(source)


def month(text):
    if not re.fullmatch(r"\d{4}-\d\d", text):
        raise argparse.ArgumentTypeError("a month is YYYY-MM")
    return text


def parser():
    p = argparse.ArgumentParser(prog="photos")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, run in (("timeline", cmd_timeline), ("folder", cmd_timeline), ("folders", cmd_folders),
                      ("info", cmd_info), ("sync", cmd_sync), ("thumbs", cmd_thumbs), ("view", cmd_view), ("watch", cmd_watch)):
        s = sub.add_parser(name)
        s.set_defaults(run=run)
        s.add_argument("--json", action="store_true")
        s.add_argument("--cached", action="store_true")
        if name in ("timeline", "folder"):
            s.add_argument("--month", type=month)
            s.add_argument("--counts", action="store_true")
        if name == "folder":
            s.add_argument("folder")
        if name in ("info", "view"):
            s.add_argument("file")
        if name == "view":
            s.add_argument("--copy", action="store_true")
        if name == "thumbs":
            s.add_argument("files", nargs="+")
        if name == "sync":
            s.add_argument("--background", action="store_true")
    return p


def main(argv):
    args = parser().parse_args(argv)
    sys.stdout.reconfigure(errors="backslashreplace")       # a file's name that isn't UTF-8
    source = library.DiskSource()
    try:
        try:
            got, show = args.run(index.connect(source), source, args) or (None, None)
        except sqlite3.DatabaseError as e:
            if not index.damaged(e):
                raise
            index.discard(source)
            got, show = args.run(index.connect(source), source, args) or (None, None)
    except BrokenPipeError:
        raise
    except (library.LibraryError, OSError, sqlite3.Error) as e:
        print(f"photos: {e}", file=sys.stderr)
        return 1
    if got is not None:
        if args.json:
            json.dump(got, sys.stdout, separators=(",", ":"))
            print()
        else:
            show(got)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (BrokenPipeError, KeyboardInterrupt):
        os._exit(1)
