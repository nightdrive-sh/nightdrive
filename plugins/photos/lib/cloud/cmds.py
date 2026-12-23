"""`photos cloud …` in a terminal, and with --json for programs"""
import argparse
import shlex
import sys
import time


from . import Stop, check, run


def _size(n):
    for unit, by in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if n >= by:
            return f"{n / by:.1f} {unit}"
    return f"{n / 1e3:.0f} kB"


def _when(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "never"


def _told(args):
    """How far it is, on stderr in a terminal"""
    if args.json or not sys.stderr.isatty():
        return None
    return lambda text: print(f"  {text}", file=sys.stderr)


def _failed(got):
    for f in got["failed"]:
        print(f"photos: {f['file']}: {f['why']}", file=sys.stderr)
    if got.get("error"):
        print(f"photos: {got['error']['text']}", file=sys.stderr)


def _unmounted(got):
    for folder in got["unmounted"]:
        print(f"photos: {folder or 'the library'}: its disk isn't mounted, so what is missing there is left as it is in the cloud. "
              f"If that disk is no longer in use: photos cloud upload --forget-disk {shlex.quote(folder or '.')}", file=sys.stderr)


def _answer(got, stop):
    return {**got, "error": {"kind": stop.kind, "text": str(stop)} if stop else None}


def cmd_status(source, _args):
    def show(s):
        if not s["remote"]:
            print("Photos Cloud isn't set up: photos cloud setup REMOTE")
            return
        print(f"{'Cloud':<12}{s['remote']}{'  (at work now)' if s['running'] else ''}")
        if s.get("error"):
            print(f"photos: {s['error']['text']}", file=sys.stderr)
            return
        rows = [("In the cloud", s["cloud"]), ("To be sent", s["waiting"])]
        for name, n in rows:
            print(f"{name:<14}{n['count']:>8}  {_size(n['bytes'])}")
        for name, n in (("Gone from here", s["gone"]), ("Only in cloud", s["only_cloud"]), ("Not as sent", len(s["wrong"]))):
            if n:
                print(f"{name:<14}{n:>8}")
        print(f"Uploaded {_when(s['uploaded'])}, verified {_when(s['verified'])}")
        _unmounted(s)
        for f in s["problems"]:
            print(f"photos: {f['file']}: {f['why']}", file=sys.stderr)
        if s["last_error"]:
            print(f"photos: the last run stopped: {s['last_error']['text']}", file=sys.stderr)
    return check.status(source), show


def cmd_upload(source, args):
    disk = args.forget_disk
    if disk is not None:
        disk = "" if disk in (".", source.root) else disk.removeprefix(f"{source.root}/").rstrip("/")
    def show(g):
        print(f"{g['uploaded']} sent and checked ({_size(g['bytes'])}), {g['moved']} moved, {g['trashed']} to the cloud's trash")
        if g["held"]:
            print(f"{g['held']} photos have gone from this computer at once, so they are left as they are in the cloud. "
                  "If you deleted them: photos cloud upload --deleted", file=sys.stderr)
        _unmounted(g)
        _failed(g)
    return _answer(*run.upload(source, args.deleted, _told(args), disk)), show


def cmd_verify(source, args):
    def show(g):
        print(f"{g['checked']} read back, {g['checked'] - len(g['failed'])} as they were sent ({_size(g['bytes'])})")
        _failed(g)
    return _answer(*check.verify(source, args.download, _told(args))), show


def cmd_setup(source, args):
    def show(g):
        print(f"Photos Cloud is at {g['remote']}. " + (
            "photos cloud upload sends the library there." if g["record"] else
            "It has this library from before: photos cloud rebuild reads what is there first."))
    return check.set_up(source, args.remote, args.moved, args.take_over), show


def cmd_rebuild(source, args):
    def show(g):
        print(f"{g['both']} here and in the cloud, {g['only_cloud']} only in the cloud")
        _failed(g)
    return check.rebuild(source, _told(args)), show


def cmd_cloud(_db, source, args):
    try:
        return args.act(source, args)
    except Stop as e:
        if not args.json:
            raise
        return _answer({"failed": []}, e), None


def add(sub):
    p = sub.add_parser("cloud")
    p.set_defaults(run=cmd_cloud, act=cmd_status, cached=False)
    p.add_argument("--json", action="store_true")
    which = p.add_subparsers(dest="what")
    for name, act in (("status", cmd_status), ("upload", cmd_upload), ("verify", cmd_verify), ("setup", cmd_setup),
                      ("rebuild", cmd_rebuild)):
        s = which.add_parser(name)
        s.set_defaults(act=act)
        s.add_argument("--json", action="store_true", default=argparse.SUPPRESS)     # else it would undo the one before it
        if name == "upload":
            s.add_argument("--deleted", action="store_true")
            s.add_argument("--forget-disk", metavar="FOLDER")
        if name == "verify":
            s.add_argument("--download", action="store_true")
        if name == "setup":
            s.add_argument("remote")
            s.add_argument("--moved", action="store_true")
            s.add_argument("--take-over", action="store_true")


