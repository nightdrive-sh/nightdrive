"""`photos icloud …`, for a terminal and with --json for the window. An answer that didn't go well has "error": {"kind", "text"}"""
import argparse
import contextlib
import json
import shutil
import sys
import time

from cloud import local, progress

from . import Stop, auto, clock, conf, fetch, install, ledger, remote, session, units


def _size(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def _error(stop):
    return {"kind": stop.kind, "text": str(stop)}


def _told(args):
    """How far a run is, on one line of a terminal"""
    if args.json or getattr(args, "auto", False) or not sys.stderr.isatty():
        return None
    return lambda text: print(f"\r\033[K{text}", end="", file=sys.stderr, flush=True)


# ── How it stands ──

def cmd_status(source, _args):
    got, f, failed, count, trouble = None, auto.state(), [], 0, None
    try:
        got = conf.get(source.root)
        if got:
            with ledger.using(source.root) as led:
                failed, count = led.failed(), led.count()
    except Stop as e:
        trouble = _error(e)
    account = session.account()
    if not trouble and "stop" in f:
        trouble = {"kind": f["stop"]["kind"], "text": f["stop"]["text"], "since": f["stop"]["since"]}
    now = progress.read("icloud")
    out = {"signed": "no" if not account else "expired" if "signin" in f else "yes", "account": account, "installed": install.ready(),
           "setUp": bool(got), "since": got and got["since"], "auto": bool(got and got["auto"]), "running": now, "last": f.get("last"),
           "fetched": count, "failed": failed, "trouble": trouble}

    def show(g):
        print({"no": "Not signed in to iCloud: photos icloud signin", "yes": f"Signed in as {account}",
               "expired": f"Apple asks {account} to sign in again: photos icloud signin"}[g["signed"]])
        if not g["setUp"]:
            print(trouble["text"] if trouble else conf.UNSET)
            return
        print(f"Photos added {'since ' + g['since'] if g['since'] else 'at any time'}: {count} fetched, "
              f"{'by itself once an hour' if g['auto'] else 'only with photos icloud fetch (by itself: photos icloud auto on)'}")
        if now:
            print(f"Fetching now: {now.get('done', 0)} photos, {_size(now.get('bytes', 0))}")
        if g["last"]:
            print(f"Last time {time.strftime('%Y-%m-%d %H:%M', time.localtime(g['last']['at']))}: {g['last']['photos']} photos")
        if trouble:
            print(trouble["text"])
        for p in failed:
            print(f"{p['file']} hasn't come: {p['why']}")
    return out, show


# ── Signing in and out ──

def _window():
    """The window's side of signing in, a JSON line each way (apple.py's, after the first): the password is in no command line"""
    def read():
        line = sys.stdin.readline()
        try:
            got = json.loads(line) if line else None
        except ValueError:
            got = None
        return got if isinstance(got, dict) else None

    def code(asked):
        print(json.dumps({"ask": asked}), flush=True)
        return read()
    given = read() or {}
    return str(given.get("account") or ""), str(given.get("password") or ""), code


def _terminal():
    import getpass
    if not sys.stdin.isatty():
        raise Stop("signin", "photos icloud signin asks for the password: run it in a terminal.")
    print("The password goes to Apple only, and isn't saved.", file=sys.stderr)
    who = input("Apple account (email): ").strip()

    def code(asked):
        if asked["wrong"]:
            print("That wasn't it.", file=sys.stderr)
        for n, phone in enumerate(asked["phones"], 1):
            print(f"  {n}: a text message to {phone['number']}", file=sys.stderr)
        got = input("The code Apple " + ("sent" if asked["sms"] is not None else "shows on your devices") + (
            ", or a number above: " if asked["phones"] else ": ")).strip()
        if got.isdigit() and 0 < int(got) <= len(asked["phones"]) and len(got) < 6:
            return {"sms": asked["phones"][int(got) - 1]["id"]}
        return {"code": got} if got else None
    return who, getpass.getpass("Password: ") if who else "", code


def cmd_signin(source, args):
    args.json = args.json or args.stdin
    conf.may(source.root)
    with session.locked() as lock:
        install.ensure(None if args.json else lambda text: print(text, file=sys.stderr))
        who, password, code = _window() if args.stdin else _terminal()
        if not who or not password:
            raise Stop("signin", "Not signed in.")
        session.sign_in(lock, who, password, code)
        auto.signed()
        out = {"account": session.account(), "libraries": [], "error": None}
        try:
            with remote.ICloud(session.folder(), lock) as icloud:
                out["libraries"] = [{"shared": z["shared"]} for z in icloud.open()]
        except Stop as e:       # signed in, but the photos can't be read: Advanced Data Protection, or iCloud on the web turned off
            out["error"] = _error(e)
    units.follow()

    def show(g):
        print(f"Signed in as {g['account']}")
        if g["error"]:
            print(f"photos: {g['error']['text']}", file=sys.stderr)
        elif not conf.get(source.root):
            print("Next, what is to be fetched: photos icloud setup --since DATE, or --all")
    return out, show


def cmd_signout(source, args):
    if conf.get(source.root):
        conf.put(source.root, auto=False)
    units.stop()
    with session.locked(wait=20):
        session.forget()
        auto.signed()
        if args.program:
            install.remove()
    units.follow()
    return {"signed": "no"}, lambda _: print("Signed out: the session is gone from this computer. Your photos stay here and in iCloud. "
                                             "To end it at Apple too, remove this browser from your devices at account.apple.com")


# ── Fetching ──

def _since(args):
    if args.all:
        return None
    if not (at := conf.day(args.since)):
        raise Stop("setup", f"{args.since} isn't a day: YYYY-MM-DD")
    if at.timestamp() > clock.now():
        raise Stop("setup", f"{args.since} is yet to come")
    return args.since


def cmd_setup(source, args):
    conf.may(source.root)
    since, had = _since(args), None
    with contextlib.suppress(Stop):     # settings that can't be used are what this puts right
        had = conf.get(source.root)
    with session.locked():
        ledger.make(source.root)
        with ledger.using(source.root) as led:
            led["mount"] = local.mounted(source.root, "")
            if not had or had["since"] != since:
                led.again()
        conf.put(source.root, since=since)
    return {"since": since}, lambda g: print(
        f"Photos added to iCloud {'since ' + since if since else 'at any time'} come to {source.root}/iCloud.\n"
        "To see which first: photos icloud fetch --dry-run. To fetch: photos icloud fetch, and by itself: photos icloud auto on")


def _dry(source, args):
    got = conf.get(source.root)
    asked = args.all or args.since
    if not got and not asked:
        raise Stop("setup", "Which photos? photos icloud fetch --dry-run --since DATE, or --all")
    since = conf.begins(_since(args) if asked else got["since"])
    with session.locked() as lock, ledger.using(source.root) if got else ledger.none() as led, \
            progress.Now("icloud", "look", _told(args)) as now, _icloud(lock) as icloud:
        out = fetch.Run(source, icloud, led, since, now=now, dry=True, every=bool(asked)).run()
    out["free"] = shutil.disk_usage(source.root).free

    def show(g):
        _line()
        for f in g["files"]:
            print(f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(f['added']))}  {_size(f['size']):>9}  {f['file']}{'  (shared)' if f['shared'] else ''}")
        print(f"{g['photos']} photos would come ({_size(g['bytes'])}), {g['known']} are here already")
        _failed(g)
    return out, show


@contextlib.contextmanager
def _icloud(lock):
    if not session.account():
        raise Stop("signin", "Not signed in to iCloud: photos icloud signin")
    install.ensure()
    with remote.ICloud(session.folder(), lock) as icloud:
        yield icloud


def _line():
    if sys.stderr.isatty():
        print("\r\033[K", end="", file=sys.stderr)


def _failed(got):
    for p in got["failed"]:
        print(f"photos: {p['file']}: {p['why']}", file=sys.stderr)


def cmd_fetch(source, args):
    if args.auto and auto.waits(source.root):
        return None, None
    conf.may(source.root)
    if args.dry_run:
        return _dry(source, args)
    if args.all or args.since:
        raise Stop("setup", "--since and --all are for a dry run; what is fetched is chosen with photos icloud setup")
    set_up, got, stop, failed = conf.need(source.root), {"photos": 0, "bytes": 0, "known": 0, "failed": []}, None, []
    try:
        with session.locked() as lock, ledger.using(source.root) as led:
            try:
                with progress.Now("icloud", "fetch", _told(args)) as now, _icloud(lock) as icloud:
                    run = fetch.Run(source, icloud, led, conf.begins(set_up["since"]), auto.hold() if args.auto else None, now)
                    got = run.got
                    run.run()
            except Stop as e:
                stop = e
            failed = led.failed()
    except Stop as e:       # the lock, or the ledger
        stop = e
    except OSError as e:
        stop = Stop("failed", str(e))
    auto.after(got, stop, failed, args.auto)
    if args.auto:           # what is wrong has been told: the unit itself hasn't failed
        if stop and stop.kind not in auto.QUIET:
            print(f"photos: {stop}", file=sys.stderr)
        return None, None

    def show(g):
        _line()
        print(f"{g['photos']} photos fetched ({_size(g['bytes'])}), {g['known']} were here already")
        _failed(g)
        if stop:
            print(f"photos: {stop}", file=sys.stderr)
    return {k: v for k, v in got.items() if k != "files"} | {"error": _error(stop) if stop else None}, show


def cmd_auto(source, args):
    if args.on:
        conf.need(source.root)
        conf.may(source.root)
        conf.put(source.root, auto=args.on == "on")
        if args.on == "off":
            units.stop()
    units.follow()
    on = bool((got := conf.get(source.root)) and got["auto"])
    return {"auto": on}, lambda g: print("New photos come by themselves, within an hour" + (
        "" if session.account() else " once you have signed in: photos icloud signin") if g["auto"] else "Photos come only with photos icloud fetch")


def cmd_icloud(_db, source, args):
    try:
        return args.act(source, args)
    except Stop as e:
        if args.json:
            return {"error": _error(e)}, None
        raise


def add(sub):
    p = sub.add_parser("icloud")
    p.set_defaults(run=cmd_icloud, act=cmd_status, cached=False)
    p.add_argument("--json", action="store_true")
    which = p.add_subparsers(dest="what")
    for name, act in (("status", cmd_status), ("signin", cmd_signin), ("signout", cmd_signout), ("setup", cmd_setup), ("fetch", cmd_fetch),
                      ("auto", cmd_auto)):
        s = which.add_parser(name)
        s.set_defaults(act=act)
        s.add_argument("--json", action="store_true", default=argparse.SUPPRESS)     # else it would undo the one before it
        if name == "signin":
            s.add_argument("--stdin", action="store_true")
        if name == "signout":
            s.add_argument("--program", action="store_true")
        if name in ("setup", "fetch"):
            day = s.add_mutually_exclusive_group(required=name == "setup")
            day.add_argument("--since", metavar="YYYY-MM-DD")
            day.add_argument("--all", action="store_true")
        if name == "fetch":
            s.add_argument("--dry-run", action="store_true")
            s.add_argument("--auto", action="store_true")       # the timer's: only when it is time, and quiet about it
        if name == "auto":
            s.add_argument("on", nargs="?", choices=("on", "off"))
