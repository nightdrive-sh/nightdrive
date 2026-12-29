"""`photos icloud …`, for a terminal and with --json for the window. An answer that didn't go well has "error": {"kind", "text"}"""
import argparse
import contextlib
import hashlib
import json
import shutil
import signal
import sys
import time

from cloud import progress

from . import Stop, auto, clock, conf, fetch, here, install, ledger, onward, session, units

WAIT = 900      # s a sign-in waits for the user with the lock, which the timer's fetch needs


def _size(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def _every(minutes):
    return "once an hour" if minutes == 60 else f"every {minutes} minutes"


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
           "setUp": bool(got), "since": got and got["since"], "auto": bool(got and got["auto"]), "every": got["every"] if got else conf.USUAL, "ended": f.get("ended", 0), "came": f.get("came", 0), "running": now, "last": f.get("last"),
           "fetched": count, "failed": failed, "trouble": trouble,
           "hold": auto.waits_for(got), "now_file": str(progress.file("icloud"))}

    def show(g):
        print({"no": "Not signed in to iCloud: photos icloud signin", "yes": f"Signed in as {account}",
               "expired": f"Apple asks {account} to sign in again: photos icloud signin"}[g["signed"]])
        if not g["setUp"]:
            print(trouble["text"] if trouble else conf.UNSET)
            return
        print(f"Photos added {'since ' + g['since'] if g['since'] else 'at any time'}: {count} downloaded, "
              f"{'automatically ' + _every(g['every']) if g['auto'] else 'only with photos icloud fetch (automatically: photos icloud auto on)'}")
        if now:
            print(f"Downloading now: {now.get('done', 0)} photos, {_size(now.get('bytes', 0))}")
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
        if not asked["sent"]:
            print("Apple didn't send a code that way.", file=sys.stderr)
        if asked["sms"] is not None:
            print("  0: a code on your devices", file=sys.stderr)
        for n, phone in enumerate(asked["phones"], 1):
            print(f"  {n}: a text message to {phone['number']}", file=sys.stderr)
        got = input("The code Apple " + ("sent" if asked["sms"] is not None else "shows on your devices") + (
            ", or a number above: " if asked["phones"] else ": ")).strip()
        if got == "0":
            return {"sms": None}
        if got.isdigit() and 0 < int(got) <= len(asked["phones"]) and len(got) < 6:
            return {"sms": asked["phones"][int(got) - 1]["id"]}
        return {"code": got} if got else None
    return who, getpass.getpass("Password: ") if who else "", code


@contextlib.contextmanager
def _ended():
    """A sign-in the window gives up ends as any other that fails: nothing halfway is left, nor an install still running"""
    def end(*_):
        raise Stop("signin", "Not signed in.")
    was = signal.signal(signal.SIGTERM, end)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, was)


@contextlib.contextmanager
def _within(seconds):
    def late(*_):
        raise Stop("signin", "Not signed in: no code came in time.")
    was = signal.signal(signal.SIGALRM, late)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, was)


def cmd_signin(source, args):
    args.json = args.json or args.stdin
    conf.may(source.root)
    # Before the lock: a question nobody answers would hold up every fetch
    who, password, code = _window() if args.stdin else _terminal()
    if not who or not password:
        raise Stop("signin", "Not signed in.")
    with _ended(), session.locked() as lock:
        install.ensure(None if args.json else lambda text: print(text, file=sys.stderr))
        with _within(WAIT):
            session.sign_in(lock, who, password, code)
        auto.signed()
        out = {"account": session.account(), "libraries": [], "error": None}
        try:
            with session.reading(lock) as icloud:
                out["libraries"] = [{"shared": z["shared"]} for z in icloud.open()]
        except Stop as e:       # signed in, but the photos can't be read: Advanced Data Protection, or iCloud on the web turned off
            out["error"] = _error(e)
    units.follow()

    def show(g):
        print(f"Signed in as {g['account']}")
        if g["error"]:
            print(f"photos: {g['error']['text']}", file=sys.stderr)
        elif not conf.get(source.root):
            print("Next, choose which photos to download: photos icloud setup --since DATE, or --all")
    return out, show


def cmd_signout(source, args):
    units.stop()
    with session.locked(wait=20):
        session.sign_out()          # first: whatever else can't be done, the session is gone
        if args.program:
            install.remove()
    units.follow()
    with contextlib.suppress(Stop, OSError):        # settings that can't be read or written don't matter to a timer that is off
        auto.signed()
        if conf.get(source.root):
            conf.put(source.root, auto=False)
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
            was, led["mounts"] = led["mounts"], here.disks(source.root, led["mounts"])
            if not had or had["since"] != since or was != led["mounts"]:        # what waited for a disk now out of use may come
                led.again()
        conf.put(source.root, since=since)
        auto.chosen()
    return {"since": since}, lambda g: print(
        f"Photos added to iCloud {'since ' + since if since else 'at any time'} come to {source.root}/iCloud.\n"
        "To see which first: photos icloud fetch --dry-run. To download: photos icloud fetch, and automatically: photos icloud auto on")


def _dry(source, args):
    got = conf.get(source.root)
    asked = args.all or args.since
    if not got and not asked:
        raise Stop("setup", "Which photos? photos icloud fetch --dry-run --since DATE, or --all")
    since = conf.begins(_since(args) if asked else got["since"])
    with session.locked() as lock, ledger.using(source.root) if got else ledger.none() as led, \
            progress.Now("icloud", "look", _told(args)) as now, _icloud(lock) as icloud:
        out = fetch.Run(source, icloud, led, since, now=now, dry=True, every=bool(asked) or led["account"] != _who()).run()
    out["free"] = shutil.disk_usage(source.root).free

    def show(g):
        _line()
        for f in g["files"]:
            print(f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(f['added']))}  {_size(f['size']):>9}  {f['file']}{'  (shared)' if f['shared'] else ''}"
                  f"{'  (compared first with the one here)' if f['compare'] else ''}")
        print(f"{g['photos']} photos would come ({_size(g['bytes'])}), {g['known']} are here already")
        _failed(g)
    return out, show


@contextlib.contextmanager
def _icloud(lock):
    if not session.account():
        raise Stop("signin", "Not signed in to iCloud: photos icloud signin")
    install.ensure()
    with session.reading(lock) as icloud:
        yield icloud


def _who():
    """The account, as the ledger has it: only to tell whether it is another one than before"""
    return hashlib.sha256((session.account() or "").casefold().encode()).hexdigest()[:16]


def _line():
    if sys.stderr.isatty():
        print("\r\033[K", end="", file=sys.stderr)


def _failed(got):
    for p in got["failed"]:
        print(f"photos: {p['file']}: {p['why']}", file=sys.stderr)


def cmd_fetch(source, args):
    if args.auto and (auto.waits(source.root) or args.timer and auto.early(source.root)):
        return None, None
    conf.may(source.root)
    if args.dry_run:
        return _dry(source, args)
    if args.all or args.since:
        raise Stop("setup", "--since and --all are for a dry run; which photos are downloaded is chosen with photos icloud setup")
    set_up, got, stop, failed = conf.need(source.root), {"photos": 0, "bytes": 0, "known": 0, "failed": []}, None, []
    try:
        with session.locked() as lock, ledger.using(source.root) as led:
            try:
                with progress.Now("icloud", units.AUTO if args.auto else "fetch", _told(args)) as now, _icloud(lock) as icloud:
                    if led["account"] != (who := _who()):       # another account's libraries have the same names
                        led.again()
                        led["account"] = who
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
    auto.after(got, stop, failed, args.auto or args.apart, set_up["every"])
    if got["photos"]:       # those that came before it was cut short too
        onward.send(source.root, args.auto or args.apart)
    if args.auto:           # what is wrong has been told: the unit itself hasn't failed
        if stop and stop.kind not in auto.QUIET:
            print(f"photos: {stop}", file=sys.stderr)
        return None, None

    def show(g):
        _line()
        print(f"{g['photos']} photos downloaded ({_size(g['bytes'])}), {g['known']} were here already")
        _failed(g)
        if stop:
            print(f"photos: {stop}", file=sys.stderr)
    return {k: v for k, v in got.items() if k != "files"} | {"error": _error(stop) if stop else None}, show


def cmd_start(source, args):
    conf.need(source.root)
    conf.may(source.root)
    if not session.account():
        raise Stop("signin", "Not signed in to iCloud: photos icloud signin")
    units.start(source.root, args.auto)
    return {"started": True}, lambda _: print("Downloading in the background: photos icloud says how it goes, photos icloud stop ends it")


def cmd_stop(_source, _args):
    units.stop()
    return {"stopped": True}, lambda _: print("Stopped. What had come stays, and the rest comes the next time")


def cmd_auto(source, args):
    if args.on:
        conf.need(source.root)
        conf.may(source.root)
        conf.put(source.root, auto=args.on == "on")
        if args.on == "off":
            units.stop(by_itself=True)
    units.follow()
    on = bool((got := conf.get(source.root)) and got["auto"])
    return {"auto": on, "every": got["every"] if got else conf.USUAL}, lambda g: print("New photos are downloaded automatically, " + _every(g["every"]) + (
        "" if session.account() else " once you have signed in: photos icloud signin") if g["auto"] else "Photos are downloaded only with photos icloud fetch")


def cmd_every(source, args):
    if args.minutes:
        conf.need(source.root)
        conf.put(source.root, every=args.minutes)
    got = conf.get(source.root) or {"every": conf.USUAL, "auto": False}
    return {"every": got["every"]}, lambda g: print(f"New photos are looked for {_every(g['every'])}" + (
        "" if got["auto"] else ", once automatic downloads are on: photos icloud auto on"))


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
                      ("start", cmd_start), ("stop", cmd_stop), ("auto", cmd_auto), ("every", cmd_every)):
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
            s.add_argument("--timer", action="store_true")      # with --auto: only when it is time by how often the user wants it
            s.add_argument("--apart", action="store_true")      # the window's (units.start), which may have been closed since
        if name == "start":
            s.add_argument("--auto", action="store_true")       # as the timer's: it waits for a network that isn't metered
        if name == "auto":
            s.add_argument("on", nargs="?", choices=("on", "off"))
        if name == "every":
            s.add_argument("minutes", nargs="?", type=int, choices=conf.EVERY)
