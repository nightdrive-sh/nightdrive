"""`photos cloud …` in a terminal, and with --json for programs"""
import argparse
import json
import re
import shlex
import sys
import time

import acts
import index
from common import in_library

from . import Stop, auto, browse, browse_cmds, check, conf, ended, fetch, free, keep, place_cmds, rebuild, run, share, state, tell, units

UNITS = {"KB": 10**3, "MB": 10**6, "GB": 10**9, "TB": 10**12}


def _size(n):
    for unit, by in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if n >= by:
            return f"{n / by:.1f} {unit}"
    return f"{n / 1e3:.0f} kB"


def size(text):
    """200, 200GB, 1.5TB in bytes"""
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?) ?([kmgt]b)?", text.strip(), re.I)
    if not m or not (n := int(float(m[1].replace(",", ".")) * UNITS[(m[2] or "GB").upper()])):
        raise argparse.ArgumentTypeError("a limit is a size, as 200GB")
    return n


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
        print(f"photos: {folder or 'the library'}: its disk isn't mounted, so what has gone from the library, which may be on it, is left as it is in the cloud. "
              f"If that disk is no longer in use: photos cloud upload --forget-disk {shlex.quote(folder or '.')}", file=sys.stderr)


def _answer(got, stop):
    return {**got, "error": {"kind": stop.kind, "text": str(stop)} if stop else None}


def cmd_status(source, db, _args):
    if conf.reads(source.root):
        return browse.status(source, db, conf.looks(source.root)), lambda s: browse_cmds.show(s, _size, _when)

    def show(s):
        if not s["remote"]:
            print("Photos Cloud isn't set up: photos cloud setup REMOTE")
            return
        print(f"{'Cloud':<12}{s['remote']}{'  (at work now)' if s['running'] else ''}")
        if s.get("error"):
            print(f"photos: {s['error']['text']}", file=sys.stderr)
            return
        rows = [("In the cloud", s["cloud"]), ("To upload", s["waiting"]), ("Here", s["local"])]
        for name, n in rows:
            print(f"{name:<16}{n['count']:>8}  {_size(n['bytes'])}")
        for name, n in (("Gone from here", s["gone"]), ("Only in cloud", s["only_cloud"]), ("Kept here", s["kept"]), ("Not as uploaded", len(s["wrong"]))):
            if n:
                print(f"{name:<16}{n:>8}")
        print(f"The oldest photos are only in the cloud when this computer has more than {_size(s['limit'])} ({_size(s['here']['bytes'])} now)" if s["free"] else
              "All photos stay on this computer")
        print("New photos are uploaded automatically" + (f", but not now: {auto.WHY[s['hold']]}" if s["hold"] else "") if s["auto"] else
              "Photos are uploaded only with photos cloud upload")
        print(f"Uploaded {_when(s['uploaded'])}, verified {_when(s['verified'])}")
        _unmounted(s)
        for f in s["problems"]:
            print(f"photos: {f['file']}: {f['why']}", file=sys.stderr)
        if s["held"]:
            print(f"photos: {s['held']} photos went from this computer at once, so they are left as they are in the cloud. "
                  "If you deleted them: photos cloud upload --deleted", file=sys.stderr)
        if s["last_error"]:
            print(f"photos: the last run stopped: {s['last_error']['text']}", file=sys.stderr)
    return check.status(source), show


def _freed(g):
    print(f"{g['removed']} removed from this computer ({_size(g['bytes'])}), and in the cloud")
    if g["over"]:
        print(f"Still {_size(g['over'])} over the limit: what is left is kept here, was uploaded within a day, isn't checked in "
              "the cloud yet or isn't on the timeline (videos, raw files)", file=sys.stderr)


def _hold(source, set_up, by_itself):
    """Why an upload under way is to send no more, asked again as it goes on (run.send). One that the user started on a metered
    network goes on there; one that comes to such a network, as a phone's on a journey, doesn't"""
    if by_itself:
        return lambda: auto.WHY.get(auto.waits(source.root), "")
    if auto.hold(set_up) == "metered":
        return None
    return lambda: f"{auto.WHY['metered']}: start it again to upload all the same" if auto.hold(set_up) == "metered" else ""


def cmd_upload(source, db, args):
    disk = args.forget_disk
    if disk is not None:
        disk = "" if disk in (".", source.root) else disk.removeprefix(f"{source.root}/").rstrip("/")
    def show(g):
        print(f"{g['uploaded']} uploaded and checked ({_size(g['bytes'])}), {g['moved']} moved, {g['trashed']} to the cloud's trash")
        if g["held"]:
            print(f"{g['held']} photos have gone from this computer at once, so they are left as they are in the cloud. "
                  "If you deleted them: photos cloud upload --deleted", file=sys.stderr)
        if g["freed"]:
            _freed(g["freed"])
        _unmounted(g)
        _failed(g)
    if args.auto and conf.reads(source.root):       # the timer's: here it is to see what is new there
        browse.by_itself(source, db)
        return None, None
    if args.auto and auto.waits(source.root):
        return None, None
    set_up = conf.need(source.root)
    if args.auto and not auto.due(set_up["id"]):
        return None, None
    # After a run that stopped, what it didn't come to is among those that didn't go: all are tried then
    patient = args.auto and not auto.due(set_up["id"], "some") and not auto.failing(set_up["id"])
    try:
        got, stop = run.upload(source, args.deleted and (True if args.if_held is None else args.if_held), _told(args), disk, _hold(source, set_up, args.auto),
                               patient, args.changed)
        # Before originals leave: their pictures are in the cloud by then too
        got["shared"], stop = (None, stop) if stop else share.share(source, db, _told(args), _hold(source, set_up, args.auto))
    except Stop as e:       # before it began
        ended.note(set_up["id"], "upload", e)
        if e.kind != "busy":
            auto.after(set_up, {"failed": []}, e)
        if args.auto:
            print(f"photos: {e}", file=sys.stderr)
            return None, None
        raise
    auto.after(set_up, got, stop, patient)
    # The only copies, found so as they were moved: told of once, as they are on record from then on
    tell.mismatch(set_up["remote"], {"mismatched": got["damaged"], "lost": got["damaged"]})
    ended.note(set_up["id"], "upload", stop)
    got["freed"] = None
    if not stop and conf.room(source.root)[0]:
        got["freed"], stop = free.free(source, db, _told(args))
        got["failed"] = got["failed"] + got["freed"]["failed"]
        tell.mismatch(set_up["remote"], got["freed"])
    if args.auto:       # what is wrong has been told (tell.py): the unit itself hasn't failed
        if not stop:
            auto.brought(source, db)
        _failed(_answer(got, stop))
        return None, None
    return _answer(got, stop), show


def cmd_free(source, db, args):
    if conf.reads(source.root):
        return browse_cmds.limit(source, args), lambda g: print(f"Opened photos may use up to {_size(g['limit'])} on this computer")
    if args.on is None and not args.limit:
        def show(g):
            _freed(g)
            _failed(g)
        got, stop = free.free(source, db, _told(args))
        tell.mismatch(conf.need(source.root)["remote"], got)
        return _answer(got, stop), show
    if args.on == "on":
        with state.beside(conf.need(source.root)["id"]) as st:
            if not (st["uploaded"] and st["verified"]):
                raise Stop("setup", "Space can be freed up only when everything is in the cloud and has been checked: "
                           "photos cloud upload, then photos cloud verify")
    with index.lock("change"):          # a run at work asks it under this: once it says off, nothing more goes
        conf.choose(source.root, **({"free": args.on == "on"} if args.on else {}), **({"limit": args.limit} if args.limit else {}))
    on, limit = conf.room(source.root)
    return {"free": on, "limit": limit}, lambda g: print(
        f"At the end of each upload the oldest photos over {_size(limit)} are removed from this computer (now: photos cloud free)"
        if on else f"All photos stay on this computer (the limit would be {_size(limit)})")


def _brought(source, db, args, files):
    """How a fetch is told of: in a terminal, or to the window (--told) as a JSON line each second"""
    if args.told:
        return fetch.brought(source, db, files, lambda f, n, of: print(json.dumps({"file": f, "got": n, "of": of}), flush=True))
    told = _told(args)
    return fetch.brought(source, db, files, told and (lambda f, n, of: told(f"{f}: {_size(n)} of {_size(of)}")))


def _files(source, args):
    """The paths given, from anywhere, or the window's own on stdin"""
    if args.stdin:
        return acts.given(sys.stdin.buffer)
    if not args.files:
        raise Stop("setup", f"Which photos? photos cloud {args.what} FILE…")
    return [in_library(source, f) for f in args.files]


def cmd_fetch(source, db, args):
    only = conf.reads(source.root)
    def show(g):
        print("\n".join(g["paths"][f] if only else f for f in g["done"]) or "Nothing downloaded")
        _failed(g)
    if bool(args.files or args.stdin) == args.all:
        raise Stop("setup", "Which photos? photos cloud fetch FILE…, or --all")
    if args.all:
        conf.need(source.root)      # where it only looks, they would push each other out
    files = fetch.only_there(source) if args.all else _files(source, args)
    return _brought(source, db, args, files), show


def cmd_keep(source, db, args):
    """Those that are only in the cloud come here at once, as they are to be here"""
    files, on, cloud = _files(source, args), args.what == "keep", conf.need(source.root)["id"]
    with state.beside(cloud) as st:
        rows = {f: st.at(f) for f in files}
        wrong = [f for f in files if not source.local(f) and not (rows[f] or f in keep.load(cloud))]
        keep.change(cloud, st, source.root, [f for f in files if f not in wrong], on)
    got = _brought(source, db, args, [f for f in files if f not in wrong]) if on else {"done": files, "failed": []}
    got["failed"] += [{"file": f, "why": "it isn't a file of the library"} for f in wrong]

    def show(g):
        print(f"{len(g['done'])} {'stay on this computer' if on else 'may be only in the cloud'}")
        _failed(g)
    return got, show


def cmd_forget(source, _db, args):
    """Gives up on photos that are missing from the cloud or damaged there, and aren't here: off the record, as ones deleted for good"""
    done, failed = [], []
    with index.lock("change"), state.beside(conf.need(source.root)["id"]) as st:
        for f in _files(source, args):
            with st.at_once():          # an upload may be moving it
                row = st.find(f)
                if wrong := bool(row) and row.state == "wrong":
                    st.want(row.path, None)
            if wrong:
                done.append(f)
            else:
                failed.append({"file": f, "why": "it isn't one that is missing from the cloud or damaged there"})

    def show(g):
        print(f"{len(g['done'])} given up on. What the cloud has of them goes to its trash at the next upload")
        _failed(g)
    return {"done": done, "failed": failed}, show


def cmd_verify(source, _db, args):
    def show(g):
        print(f"{g['checked']} checked, {g['checked'] - len(g['failed'])} as they were uploaded ({_size(g['bytes'])})")
        _failed(g)
    set_up = conf.need(source.root)
    with ended.noted(set_up["id"], "verify"):
        got, stop = check.verify(source, args.download, _told(args))
    ended.note(set_up["id"], "verify", check.unread(got) or stop)
    tell.mismatch(set_up["remote"], got)
    return _answer(got, stop), show


def cmd_setup(source, _db, args):
    def show(g):
        if g["reads"]:
            print(f"{g['writer']} writes the cloud at {g['remote']}, so this computer only looks at it. Now: photos cloud refresh\n"
                  f"If {g['writer']} is out of use and this computer is to write it: photos cloud setup {g['remote']} --take-over")
            return
        print(f"Photos Cloud is at {g['remote']}. " + (
            "photos cloud upload takes the library there." if g["record"] else
            "It has this library from before: photos cloud rebuild reads what is there first."))
    got = check.set_up(source, args.remote, args.moved, args.take_over)
    units.follow()
    return got, show


def cmd_rebuild(source, db, args):
    def show(g):
        print(f"{g['both']} here and in the cloud, {g['only_cloud']} only in the cloud")
        if g["unseen"]:
            print(f"{g['unseen']} of those aren't on the timeline until they are downloaded: photos cloud fetch --all, or by name",
                  file=sys.stderr)
        if g["empty"]:
            print(f"Nothing is here of {', '.join(g['empty'])}. If one of those is on a disk that is away, mount it and rebuild again "
                  "before you download or upload.", file=sys.stderr)
        _failed(g)
    cloud = conf.need(source.root)["id"]
    with ended.noted(cloud, "rebuild"):
        got = rebuild.rebuild(source, _told(args), lambda f: index.about(db, f) if index.elsewhere(db, f) else None)
    ended.note(cloud, "rebuild", check.unread(got))
    tell.mismatch(conf.need(source.root)["remote"], {"mismatched": got["missing"], "lost": got["missing"]})
    return got, show


def cmd_cloud(db, source, args):
    try:
        return args.act(source, db, args)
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
                      ("rebuild", cmd_rebuild), ("fetch", cmd_fetch), ("keep", cmd_keep), ("unkeep", cmd_keep), ("forget", cmd_forget),
                      ("free", cmd_free)):
        s = which.add_parser(name)
        s.set_defaults(act=act)
        s.add_argument("--json", action="store_true", default=argparse.SUPPRESS)     # else it would undo the one before it
        if name == "upload":
            s.add_argument("--deleted", action="store_true")
            s.add_argument("--changed", action="store_true")
            s.add_argument("--if-held", metavar="KEY")          # the window's: --deleted only for those it asked about
            s.add_argument("--forget-disk", metavar="FOLDER")
            s.add_argument("--auto", action="store_true")       # the timer's: only when it is time, and quiet about it
        if name == "verify":
            s.add_argument("--download", action="store_true")
        if name == "setup":
            s.add_argument("remote")
            s.add_argument("--moved", action="store_true")
            s.add_argument("--take-over", action="store_true")
        if name in ("fetch", "keep", "unkeep", "forget"):
            s.add_argument("files", nargs="*")
            s.add_argument("--stdin", action="store_true")
            s.add_argument("--told", action="store_true")
        if name == "fetch":
            s.add_argument("--all", action="store_true")
        if name == "free":
            s.add_argument("on", nargs="?", choices=("on", "off"))
            s.add_argument("--limit", type=size)
    place_cmds.add(which)
    browse_cmds.add(which)


