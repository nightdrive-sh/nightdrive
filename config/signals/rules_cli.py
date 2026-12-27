"""`nightdrive rules …`: the signal bus's rules from a terminal, a script or Claude's tool (docs/signals.md › Rules,
Dashboard #3752). hypr/scripts/rules runs it.

  rules add ON [--if 'FIELD OP VALUE']… [--while 'TOPIC[@KEY] FIELD OP VALUE']… [--for TIME] ACTION… [--once]
            [--login] [--hub] [--expires WHEN] [--on-expire TEXT] [--label TEXT] [--check] [--json]
  rules add clock --at HH:MM [--days mon,fri] [--while …] ACTION…     at that time each day (or those days)
        --for: it fires once its conditions have held that long (90s, 10m, 2h; rules_time.py).
        --unless 'TOPIC [FIELD OP VALUE]'… --within TIME: it fires when that signal doesn't come in TIME (3d) after
        its own (rules_wait.py); a {field} in VALUE is its own signal's. Several --unless: more conditions, one topic.
        --instead: when it fires, the default notification for that signal doesn't (rules list shows them).
        --login: a rule on a state fires on its first value at login too (rules_engine.py; otherwise only a change).
        --phone after a --notify: it goes to the phone too, as a plain notification, while this computer is awake
        (phone_notify.py); an --on-expire's then as well
        --hub: the Hub's machine runs it, with this computer off, and this one doesn't (rules_hub.py): a time or a
        Home Assistant entity, --notify (to the phone) and Home Assistant's devices alone; no lock or door is opened
        ACTION, one or more, in order: --notify TITLE [--body TEXT], --remind TEXT, --claude TEXT [--to SESSION],
        --alarm TEXT (a card and a sound until acknowledged, its title the label; alarms.py),
        --run 'COMMAND ARGS' (split as a shell would, run without one), --tool NAME [--args JSON], and on a request
        (sleep.request…) --hold TEXT: its card with Continue / Cancel before it happens (holds.py). --instead on a
        request: it doesn't happen, the rule's actions do.
        WHEN: minutes (90m, 2h), a time of day (23:00: the next one), YYYY-MM-DD HH:MM, @UNIX. --on-expire: a
        notification then. --check: only checks it and prints it. --json: the rule as kept
  rules add --rule JSON|- [--check] [--card] [--by claude [--allow-run]] [--json]
        the whole rule as JSON (rules_store.py has its form): what Claude's tool gives. Its expires and for may be
        text as above (23:00, 10m). --card: the rule in words as the card's rows (rules_words.py), JSON. --by claude:
        made by Claude (#3755): a tool whose area Access closes to Claude is refused, and a run action too unless
        --allow-run (rules_add_command, which always asks on the card)
  rules list [--removed] [--json]          the rules, then the default ones: the notifications the catalogue gives
                                           (--removed: the last removed ones, for restore). --json: {rules, defaults:
                                           [rule + muted], left_out: [why a rule in the file isn't used]}
        --for-claude: without what Access doesn't let Claude read: a wait's signal and what was filled
        from it, another tool's rows (claude_view.py)
  rules mute|unmute default:TOPIC [--json] a default notification off, or back on (rules_defaults.py)
  rules hub ID on|off [--json]             a rule of yours moved to the Hub, or back to this computer
  rules hub forget COMPUTER [--json]       another computer that is no more: the Hub stops running its rules
  rules show ID [--json]
  rules remove ID|all [--json]             kept for restore; all: your own, not schedule's, remind's or Mail's
  rules restore ID [--json]                a removed one back (the undo of a remove)
  rules test TOPIC [KEY=VALUE…] [--key K] [--json]
        which rules a signal like this would fire now, the bus's states counting for while; nothing runs

After a change the bus is told to read the rules again; with no bus running, they wait in the file for it.
"""
import argparse, datetime, functools, json, os, re, shlex, sys, time

import phone_notify
import rules_defaults
import rules_hub
import rules_match
import rules_store
import rules_time

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPTS = os.path.join(HERE, "../hypr/scripts")
MCP = os.path.join(HERE, "../mcp")
MOST_MINUTES = 366 * 24 * 60     # an expiry a year ahead at the most


def fail(text, code=1):
    print(text, file=sys.stderr)
    sys.exit(code)


def tell_bus():
    rules_store.tell_bus()


def when(text, now):
    """WHEN → Unix time, or None."""
    sys.path.insert(0, SCRIPTS)
    import timers
    at = timers.when(text, now, MOST_MINUTES)
    if at is not None:
        return at
    try:
        at = datetime.datetime.fromisoformat(text.strip()).timestamp()
    except ValueError:
        return None
    return at if at > now else None


def seconds(text):
    """90, 90s, 10m, 2h, 1h30m, 3d → seconds, or None."""
    m = re.fullmatch(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", text.strip().lower())
    if not m or not any(m.groups()):
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def unless(texts, within):
    """--unless 'TOPIC [FIELD OP VALUE]'… and --within → the rule's unless."""
    topics = {t.split(None, 1)[0] for t in texts if t.strip()}
    if len(topics) != 1:
        fail("rules add: --unless names one signal: 'TOPIC [FIELD OP VALUE]', the same TOPIC in each", 2)
    if not within:
        fail("rules add: --unless needs --within TIME (3d, 2h)", 2)
    n = seconds(within)
    if not n:
        fail(f"rules add: --within {within!r}: 90s, 10m, 2h, 3d", 2)
    conds = [condition(rest[1], "if") for rest in (t.split(None, 1) for t in texts) if len(rest) > 1]
    return {"on": topics.pop(), **({"if": conds} if conds else {}), "within": n}


def condition(text, kind):
    """'FIELD OP VALUE' (if) or 'TOPIC[@KEY] FIELD OP VALUE' (while) → a condition. VALUE is JSON when it parses as
    a number, true/false or a list, else text."""
    words = text.split(None, 3 if kind == "while" else 2)
    need = 4 if kind == "while" else 3
    if len(words) == need - 1 and words[-1] == "exists":
        words.append("true")
    if len(words) != need:
        fail(f"rules: --{kind} {text!r}: " + ("'TOPIC[@KEY] FIELD OP VALUE'" if kind == "while" else
                                               "'FIELD OP VALUE'"), 2)
    c = {}
    if kind == "while":
        topic, _, key = words.pop(0).partition("@")
        c["topic"] = topic
        if key:
            c["key"] = key
    c["field"], c["op"], raw = words
    try:
        c["value"] = json.loads(raw)
        if isinstance(c["value"], dict):
            c["value"] = raw
    except ValueError:
        c["value"] = raw
    return c


class Act(argparse.Action):
    """Each action flag adds to one list, in the order given; --body, --phone, --to and --args complete the last of theirs."""

    def __call__(self, parser, ns, value, option=None):
        do = ns.do = ns.do or []
        kind = option.lstrip("-")
        if kind in ("body", "phone", "to", "args"):
            owner = {"body": "notify", "phone": "notify", "to": "claude", "args": "tool"}[kind]
            last = next((a for a in reversed(do) if a["type"] == owner), None)
            if last is None:
                parser.error(f"--{kind} goes after a --{owner}")
            if kind == "args":
                try:
                    value = json.loads(value)
                except ValueError as e:
                    parser.error(f"--args: not JSON: {e}")
            last[kind] = True if kind == "phone" else value
        elif kind == "notify":
            do.append({"type": "notify", "title": value})
        elif kind in ("remind", "claude", "hold", "alarm"):
            do.append({"type": kind, "text": value})
        elif kind == "run":
            try:
                do.append({"type": "run", "argv": shlex.split(value)})
            except ValueError as e:
                parser.error(f"--run: {e}")
        elif kind == "tool":
            do.append({"type": "tool", "tool": value, "args": {}})


def actions_of(rule):
    """The rule's actions, do's and on_expire's: whatever the JSON gave, problems() says what is wrong with it."""
    return [a for k in ("do", "on_expire") for a in (rule.get(k) if isinstance(rule.get(k), list) else [])
            if isinstance(a, dict)]


def tools_if_needed(rule):
    if not any(a.get("type") == "tool" for a in actions_of(rule)):
        return None
    sys.path.insert(0, MCP)
    import registry
    return registry.all_tools()[0]


def describe_cond(c):
    where = c["topic"] + (f"@{c['key']}" if c.get("key") else "") + " " if "topic" in c else ""
    return f"{where}{c['field']} {c['op']} {json.dumps(c.get('value'), ensure_ascii=False)}"


def describe_act(a):
    t = a["type"]
    what = {"notify": a.get("title"), "remind": a.get("text"), "claude": a.get("text"), "hold": a.get("text"), "alarm": a.get("text"),
            "run": " ".join(a.get("argv", [])), "tool": a.get("tool", "") + " " +
            json.dumps(a.get("args", {}), ensure_ascii=False)}[t]
    return f"{t}{' (your phone too)' if a.get('phone') else ''}: {what}"


@functools.cache
def phone_missing():
    """phone_notify.missing, asked once for a list of rules."""
    return phone_notify.missing()


def describe(r, now=None):
    """The rule in a few lines, as list and show print it."""
    now = time.time() if now is None else now
    head = f"{r['id']}  {r.get('label') or r['on']}"
    flags = [x for x in ("once" if r.get("once") else "", "instead of the default" if r.get("instead") else "",
                         "also at login" if r.get("login") else "",
                         "until " + datetime.datetime.fromtimestamp(r["expires"]).strftime("%Y-%m-%d %H:%M")
                         if r.get("expires") else "", "by Claude" if r.get("by") == "claude" else "") if x]
    on = r["on"]
    if on == "clock":
        days = r.get("days", list(rules_time.DAYS))
        on = f"clock {r['at']}" + ("" if len(days) == 7 else " on " + ", ".join(days)) + (
            f" ({r['zone']})" if r.get("zone") else "")
    if r.get("for"):
        on += f", held for {r['for']} s"
    if r.get("unless"):
        u = r["unless"]
        on += f", unless {u['on']} comes within {u['within']} s" + "".join(
            f" ({describe_cond(c)})" for c in u.get("if", []))
    if r.get("app") == "wait":
        on += f"  (waiting for rule {r['row']['rule']})"
    lines = [head + (f"  ({', '.join(flags)})" if flags else ""), f"    on {on}"]
    lines += [f"    if {describe_cond(c)}" for c in r.get("if", [])]
    lines += [f"    while {describe_cond(c)}" for c in r.get("while", [])]
    lines += [f"    → {describe_act(a)}" for a in r["do"]]
    lines += [f"    at expiry → {describe_act(a)}" for a in r.get("on_expire", [])]
    if r.get("hub"):
        lines.append("    " + rules_hub.said(r))
    elif phone_notify.wanted(r) and (why := phone_missing()):
        lines.append("    not on the phone now. " + why)
    return "\n".join(lines)


def out(obj, as_json, text):
    print(json.dumps(obj, ensure_ascii=False, indent=2) if as_json else text)


def cmd_add(a):
    now = time.time()
    if a.rule is not None:
        raw = sys.stdin.read() if a.rule == "-" else a.rule
        try:
            rule = json.loads(raw)
        except ValueError as e:
            fail(f"rules add: --rule isn't JSON: {e}", 2)
        if not isinstance(rule, dict):
            fail("rules add: --rule is an object", 2)
    else:
        if not a.on:
            fail("rules add: ON, the signal it waits for (mail.new, unlock), or --rule JSON", 2)
        if not a.do:
            fail("rules add: what it does: --notify, --remind, --claude, --run, --tool, --alarm or --hold", 2)
        rule = {"on": a.on, "do": a.do, "if": [condition(c, "if") for c in a.cond],
                "while": [condition(c, "while") for c in a.during], "once": a.once}
        if a.instead:
            rule["instead"] = True
        if a.login:
            rule["login"] = True
        if a.hub:
            rule["hub"] = True
        if a.label:
            rule["label"] = a.label
        if a.at:
            rule["at"] = a.at
        if a.days:
            rule["days"] = [d.strip().lower()[:3] for d in a.days.split(",") if d.strip()]
        if a.duration:
            rule["for"] = seconds(a.duration)
            if not rule["for"]:
                fail(f"rules add: --for {a.duration!r}: 90s, 10m, 2h", 2)
        if a.expires:
            at = when(a.expires, now)
            if at is None:
                fail(f"rules add: --expires {a.expires!r}: 90m, 23:00, YYYY-MM-DD HH:MM, still to come", 2)
            rule["expires"] = int(at)
        if a.unless or a.within:
            rule["unless"] = unless(a.unless, a.within)
        if a.on_expire:
            rule["on_expire"] = [{"type": "notify", "title": a.on_expire, "body": a.label or a.on,
                                  **({"phone": True} if phone_notify.wanted(rule) else {})}]
    if a.by:
        rule["by"] = a.by
    # Made whole first: a --rule may give one action as an object ("do": {…}), as rules_store accepts (#4690)
    rule = rules_store.normalise(timed(rule, now), now)
    tools = tools_if_needed(rule)
    if rule.get("by") == "claude":
        bad = claude_problems(rule, tools, a.allow_run)
        if bad:
            fail("rules add: " + "; ".join(bad), 2)
    # Asked of a new one alone: one kept waits for a Hub that is set up again
    if rule.get("hub") is True and not rules_store.problems(rule, now, tools) and rules_hub.missing(rule):
        fail("rules add: hub: " + rules_hub.missing(rule), 2)
    if phone_notify.wanted(rule) and not rules_store.problems(rule, now, tools) and phone_missing():
        fail("rules add: phone: " + phone_missing(), 2)
    if a.card:
        import catalog
        import rules_words
        r = rules_store.normalise(rule, now)
        bad = rules_store.problems(r, now, tools)
        if bad:
            fail("rules add: " + "; ".join(bad), 2)
        entries, _ = catalog.load()
        return out(rules_words.rows(r, catalog.Index(entries), tools, now), True, "")
    if a.check:
        r = rules_store.normalise(rule, now)
        bad = rules_store.problems(r, now, tools)
        if bad:
            fail("rules add: " + "; ".join(bad), 2)
        return out({"rule": r, "ok": True}, a.json, "ok\n" + describe(r, now))
    r, bad = rules_store.add(rule, tools, now)
    if r is None:
        fail("rules add: " + "; ".join(bad), 2)
    tell_bus()
    out(r, a.json, describe(r, now))


def timed(rule, now):
    """A rule given whole (Claude's) may say expires and for as the flags do: 23:00, 2h; 10m."""
    if isinstance(rule.get("expires"), str):
        at = when(rule["expires"], now)
        if at is None:
            fail(f"rules add: expires {rule['expires']!r}: 90m, 23:00, YYYY-MM-DD HH:MM, still to come", 2)
        rule = {**rule, "expires": int(at)}
    if isinstance(rule.get("for"), str):
        n = seconds(rule["for"])
        if not n:
            fail(f"rules add: for {rule['for']!r}: 90s, 10m, 2h", 2)
        rule = {**rule, "for": n}
    if isinstance(rule.get("unless"), dict) and isinstance(rule["unless"].get("within"), str):
        n = seconds(rule["unless"]["within"])
        if not n:
            fail(f"rules add: unless within {rule['unless']['within']!r}: 90s, 10m, 2h, 3d", 2)
        rule = {**rule, "unless": {**rule["unless"], "within": n}}
    return rule


def claude_problems(rule, tools, allow_run):
    """What a rule Claude makes may not have: a tool whose area Access closes to Claude (it would run there later
    without Claude asking), or a command unless the tool that always asks made it."""
    acts = actions_of(rule)
    out = []
    if not allow_run and any(a.get("type") == "run" for a in acts):
        out.append("a run action is rules_add_command's (it asks on the card each time)")
    if tools:
        sys.path.insert(0, MCP)
        import access
        rules = access.load()
        for a in acts:
            t = tools.get(a.get("tool")) if a.get("type") == "tool" else None
            if t is not None and rules.decide(t.cls, t.area, t.right) == "no":
                out.append(f"{t.name}: Access doesn't let Claude use {t.area}")
            if t is not None and not t.spec.get("in_rules", True):
                out.append(f"{t.name} asks the user each time, so no rule of Claude's runs it: the user can make one "
                           "themselves (nightdrive rules add)")
    return out


def defaults():
    """The default rules, each with muted: true or false."""
    import catalog
    entries, _ = catalog.load()
    muted = rules_defaults.read_muted()
    sent = [r for rs in rules_defaults.triggers(entries).values() for r in rs]   # an entry's sent_on (#3287)
    return entries, [{**r, "muted": r["id"] in muted} for r in [*rules_defaults.rules(entries).values(), *sent]]


def find(rid):
    rows = rules_store.read() + (defaults()[1] if rid.startswith(rules_defaults.PREFIX) else [])
    r = next((x for x in rows if x["id"] == rid), None)
    return r or fail(f"rules: no rule {rid} (rules list)")


def seen(a, rows):
    if not a.for_claude:
        return rows
    import claude_view
    return claude_view.View().rules(rows)


def cmd_list(a):
    if a.removed:
        rows = seen(a, rules_store.removed())
        return out({"rules": rows}, a.json, "\n".join(f"{describe(r)}\n    removed: {r.get('why', '')}"
                                                      for r in rows) or "No removed rules.")
    left_out = []
    rows, (_, defs) = seen(a, rules_store.read(left_out=left_out)), defaults()
    if a.json:
        rows = [{**r, "phone_missing": phone_missing()} if phone_notify.wanted(r) and phone_missing() else r
                for r in map(rules_hub.listed, rows)]
        return out({"rules": rows, "defaults": defs, "left_out": left_out}, True, "")
    print("\n".join(describe(r) for r in rows) or "No rules of your own.")
    if left_out:
        print(f"\nNot in use, to be fixed in {rules_store.path()}:")
        print("\n".join("    " + line for line in left_out))
    if defs:
        print("\nDefault notifications (rules mute ID):")
        print("\n".join(describe(r) + ("  [muted]" if r["muted"] else "") for r in defs))


def cmd_remove(a):
    gone = rules_store.remove(a.id)
    left = [r["id"] for r in rules_store.read()] if a.id == "all" else []
    note = (f"Left: {', '.join(left)} (remind cancel, schedule cancel, nightmail watch cancel, or rules remove ID)"
            if left else "")
    if not gone:
        fail("rules: no rules of your own" + (f"\n{note}" if note else "") if a.id == "all" else f"rules: no rule {a.id}")
    tell_bus()
    lines = [f"Removed {r['id']} (rules restore {r['id']})" for r in gone] + ([note] if note else [])
    out({"removed": gone, **({"left": left} if left else {})}, a.json, "\n".join(lines))


def cmd_hub(a):
    if a.id == "forget":
        return forget_computer(a)
    if a.state not in ("on", "off"):
        fail("rules hub ID on|off, or rules hub forget COMPUTER", 2)
    r, bad = rules_hub.mark(a.id, a.state == "on")
    if r is None:
        fail("rules hub: " + "; ".join(bad))
    tell_bus()
    out(r, a.json, describe(r) + ("" if a.state == "on" else "\n    The Hub stops running it at the next sync, within "
                                  "seconds when it answers (nightdrive hub sync)."))


def forget_computer(a):
    """The rules of a computer that was lost or installed anew go on in the Hub until somebody says otherwise."""
    have = rules_hub.others()
    if a.state not in have:
        fail("rules hub forget: " + ("which computer? Others with rules in the Hub: " +
                                     ", ".join(f"{n} ({k})" for n, k in have.items()) if have else
                                     "the Hub has no other computer's rules"))
    rules_hub.forget(a.state)
    rules_hub.remind_hub.kick()
    out({"forgot": a.state}, a.json, f"The Hub forgets {a.state}: its rules, reminders and phones, from the next sync. If "
        "it is still in use, it puts them back at its own.")


def cmd_mute(a):
    entries, _ = defaults()
    why = rules_defaults.set_muted(a.id, a.cmd == "mute", entries)
    if why:
        fail("rules: " + why)
    tell_bus()
    out({"id": a.id, "muted": a.cmd == "mute"}, a.json, f"{a.id}: {'muted' if a.cmd == 'mute' else 'on again'}")


def cmd_test(a):
    """Which rules fire for a signal like this, with the bus's states as they are now."""
    import wire
    data = {}
    for kv in a.data:
        k, sep, v = kv.partition("=")
        if not sep or not k:
            fail(f"rules test: {kv!r} isn't KEY=VALUE", 2)
        data[k] = json.loads(v) if re.fullmatch(r"-?\d+(\.\d+)?|true|false", v) else v
    msg, why = wire.normalise({"t": a.topic, "data": data, **({"key": a.key} if a.key else {})}, time.time())
    if msg is None:
        fail(f"rules test: {why}", 2)
    states = {}
    try:
        from cli import ask_once
        for m in ask_once({"op": "state", "patterns": ["*"]})["signals"]:
            states[(m["t"], m.get("key", ""))] = m
    except SystemExit:
        print("rules test: the bus isn't running: no states, so no while holds", file=sys.stderr)
    current = lambda t, k="": states.get((t, k))  # noqa: E731
    fired = rules_match.Index(rules_store.read()).fired(msg, current)
    instead = any(r.get("instead") for r in fired)

    # As the bus does (rules_engine.on_signal): a default rule only with no "instead", its when holding, and not one
    # its source shows itself (shown_by); an entry's sent_on (sends) whatever the user's rules do (#4690)
    def fires(r):
        if "sends" in r:
            return True
        return not instead and not r.get("shown_by") and rules_match.matches(r, msg, current)
    fired += [r for r in defaults()[1] if r["on"] == msg["t"] and not r["muted"] and fires(r)]
    out({"signal": msg, "fired": fired}, a.json, "\n".join(describe(r) for r in fired) or "None would fire.")


def main():
    try:
        run()
    except rules_store.Unreadable as e:
        fail(f"rules: {e}")


def run():
    ap = argparse.ArgumentParser(prog="nightdrive rules", description="Rules on the signal bus (docs/signals.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add", help="add a rule")
    p.add_argument("on", nargs="?")
    p.add_argument("--rule")
    p.add_argument("--if", dest="cond", action="append", default=[], metavar="'FIELD OP VALUE'")
    p.add_argument("--while", dest="during", action="append", default=[], metavar="'TOPIC[@KEY] FIELD OP VALUE'")
    for flag in ("notify", "body", "remind", "claude", "to", "run", "tool", "args", "hold", "alarm"):
        p.add_argument("--" + flag, action=Act, dest="do", default=None)
    p.add_argument("--phone", action=Act, dest="do", default=None, nargs=0)
    p.add_argument("--at", metavar="HH:MM")
    p.add_argument("--days", metavar="mon,fri")
    p.add_argument("--for", dest="duration", metavar="TIME")
    p.add_argument("--unless", action="append", default=[], metavar="'TOPIC [FIELD OP VALUE]'")
    p.add_argument("--within", metavar="TIME")
    p.add_argument("--once", action="store_true")
    p.add_argument("--instead", action="store_true")
    p.add_argument("--login", action="store_true")
    p.add_argument("--hub", action="store_true")
    p.add_argument("--expires")
    p.add_argument("--on-expire")
    p.add_argument("--label")
    p.add_argument("--by", choices=rules_store.BY)
    p.add_argument("--check", action="store_true")
    p.add_argument("--card", action="store_true")
    p.add_argument("--allow-run", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("list", help="the rules")
    p.add_argument("--removed", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("--for-claude", action="store_true")
    for name in ("show", "remove", "restore", "mute", "unmute"):
        p = sub.add_parser(name)
        p.add_argument("id")
        p.add_argument("--json", action="store_true")
    p = sub.add_parser("hub", help="run a rule on the Hub's machine, or here")
    p.add_argument("id")
    p.add_argument("state", nargs="?", metavar="on|off")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("test", help="which rules a signal would fire now")
    p.add_argument("topic")
    p.add_argument("data", nargs="*", metavar="KEY=VALUE")
    p.add_argument("--key")
    p.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.cmd == "add":
        cmd_add(a)
    elif a.cmd == "list":
        cmd_list(a)
    elif a.cmd == "show":
        r = find(a.id)
        out(r, a.json, describe(r))
    elif a.cmd in ("mute", "unmute"):
        cmd_mute(a)
    elif a.cmd == "hub":
        cmd_hub(a)
    elif a.cmd == "remove":
        if a.id.startswith(rules_defaults.PREFIX):
            fail(f"rules: {a.id} comes from the catalogue: rules mute {a.id}")
        cmd_remove(a)
    elif a.cmd == "restore":
        r, bad = rules_store.restore(a.id)
        if r is None:
            fail("rules restore: " + "; ".join(bad))
        tell_bus()
        out(r, a.json, describe(r))
    elif a.cmd == "test":
        cmd_test(a)
