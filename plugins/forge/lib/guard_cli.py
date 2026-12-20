"""`nightforge guard`: Claude's watch over the print under way (#4477, guard.py), for the window's and the menu's switch and
Ask Claude's forge_print_watch (../mcp.json), whose undo is the same command with the answer's `was`.

    nightforge guard [--json]               whether it is on, its looks and tokens, and what a sure fault does
    nightforge guard on|off [--json] [--only KEY]    for the print under way, or the one that waits to begin later;
                                            --only: only if it is still the one the answer's key named (an undo)
    nightforge guard sure alarm|pause|tell  what a sure fault does: pause and an alarm (the default), pause, or only tell
"""
import guard
import guard_claude
import later
import library
import printer

SURE_WORDS = {"alarm": "pauses it and raises an alarm", "pause": "pauses it", "tell": "only tells you"}


def current():
    """(project, its line's at, the line) of the print under way, or (None, None, None)."""
    s = printer.status()
    p = library.sent(s["file"]) if s["busy"] and s["file"] else None
    lines = p.history() if p else []
    if not lines or lines[-1].get("result"):
        return None, None, None
    return p, lines[-1]["at"], lines[-1]


def summary(g):
    """"Claude looked 4 times, 9.1k tokens"; "" before its first look."""
    n = (g or {}).get("looks") or 0
    if not n:
        return ""
    t = (g or {}).get("tokens") or 0
    return "Claude looked %s, %s tokens" % ("once" if n == 1 else "%d times" % n,
                                           "%.1fk" % (t / 1000) if t >= 1000 else str(t))


def switch(args, on):
    import cli
    if on and not guard_claude.command():
        raise cli.Stop("Claude Code isn't installed: its watch needs it")
    p, at, line = current()
    if p:
        key = "%s:%d" % (p.id, at)
        if args.only and args.only != key:
            raise cli.Stop("that print isn't under way any more")
        was = guard.set_on(p, at, on)
        name = p.data["name"]
    else:
        with later.locked():
            w = later.load()
            if not w:
                raise cli.Stop("nothing is printing or waiting to begin: tick Claude watches it as you print it")
            key = "%s:waiting:%s" % (w["id"], w["said"])
            if args.only and args.only != key:
                raise cli.Stop("that print isn't waiting any more")
            was = bool(w.get("guard"))
            later.save({**w, "guard": on})
        name = w["name"]
    now = "on" if on else "off"
    cli.out(args, {"name": name, "on": on, "now": now, "was": "on" if was else "off", "waiting": not p, "key": key},
            ["Claude watches %s" % name if on else "Claude doesn't watch %s" % name])


def show(args):
    import cli
    p, _, line = current()
    g = (line or {}).get("guard") or {}
    w = None if p else later.load()
    on = bool(g.get("on")) if p else bool(w and w.get("guard"))
    data = {"name": p.data["name"] if p else w and w["name"], "on": on, "looks": g.get("looks", 0),
            "tokens": g.get("tokens", 0), "cost": g.get("cost"), "last": g.get("last"), "sure": guard.sure()}
    if not data["name"]:
        text = "Nothing is printing"
    else:
        text = "Claude %s %s" % ("watches" if on else "doesn't watch", data["name"])
        text += "".join("; " + x for x in (summary(g), (g.get("last") or {}).get("says")) if x)
    cli.out(args, data, [text, "A sure fault " + SURE_WORDS[data["sure"]]])


def guard_(args):
    import cli
    if args.what in (None, "status"):
        return show(args)
    if args.what in ("on", "off"):
        return switch(args, args.what == "on")
    if args.what == "sure":
        if args.how not in guard.SURE:
            raise cli.Stop("guard sure takes %s" % ", ".join(guard.SURE))
        printer.save_settings(guard_sure=args.how)
        return cli.out(args, {"sure": args.how}, ["A sure fault " + SURE_WORDS[args.how]])
    raise cli.Stop("guard takes on, off or sure")


def commands(command):
    """Adds guard to cli.py's parser; command is its helper."""
    c = command("guard", guard_, "Claude's watch over the print under way: on, off, or what a sure fault does")
    c.add_argument("what", nargs="?", choices=["status", "on", "off", "sure"])
    c.add_argument("how", nargs="?", help="with sure: alarm, pause or tell")
    c.add_argument("--only", metavar="KEY", help="with on or off: only for the print its earlier answer's key names")
