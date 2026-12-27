"""The rules, kept in ~/.local/state/nightdrive/rules.json (Dashboard #3747 › Säännöt, #3752).

One store for every rule: what a person or Claude asks for ("when Matti replies, tell me"; "when I'm home and the
computer is unlocked, play Foo Fighters quietly and dim the living room"), schedule's and remind's rows (#3762,
rules_rows.py), and Mail's watches (#3763, plugins/mail/lib/watch_rules.py). The broker reads the file (never under its lock: a write is atomic) when it changes;
the commands (rules_cli.py) and the rule runner (actions.py) write it under the lock.

A rule:
  {"id": "r1a2b3c4", "on": "unlock", "if": […], "while": […] (rules_match.py), and for time (rules_time.py) either
   "on": "clock", "at": "18:00", "days": ["sun"], or "for": 600 (the conditions held that long),
   "do": [action, …] (actions.py), "once": true, "expires": UNIX, "on_expire": [action, …],
   "by": "user" | "claude", "label": "Foo Fighters at home", "created": UNIX,
   "app": "schedule" | "remind" | "mail" | "wait", "row": {…} (a row kept as this rule, claimed before it acts:
   rules_rows.py), "unless": {on, if, within} (it fires when that doesn't come in time: rules_wait.py)}
once: it is removed once it has fired. expires: it is removed then, running on_expire first (a missed "when I get
home": "You didn't get home before midnight"). instead: when it fires, the catalogue's default notification
for that signal doesn't (rules_defaults.py), and a request it fires on is cancelled, its actions done in place of the
default (holds.py). login: a rule on a state fires on its first value at login too, which otherwise isn't a change
(rules_engine.py, #4931). hub: the Hub's machine runs it, never this computer (rules_hub.py, #5735). A removed rule is kept in rules-removed.json, the last KEEP_REMOVED
removals, for restore (the undo of a remove, Claude's included); the waits an unless rule started go and come back with it.
"""
import os, time

import actions
from rules_file import Unreadable, locked, parse, write  # noqa: F401  (the store's, as its users call them)
import rules_match
import rules_time
import rules_wait
import wire

KEEP_REMOVED = 20         # removals, not rules: one may take many (a rule's waits, all)
QUICK = "quick-"          # a quick task's rule's id begins so
MAX_RULES = 500           # a person's own rules: far more than anyone writes; a runaway script stops here
MAX_ACTIONS = 10
LABEL_MAX = 120
BY = ("user", "claude")
APPS = ("schedule", "remind", "mail", rules_wait.APP)   # whose rows a rule may keep (rules_rows.py; mail: its watches;
                                                        # wait: an unless rule's waits, rules_wait.py)
KEYS = {"id", "on", "if", "while", "do", "once", "expires", "on_expire", "by", "label", "created", "at", "days", "for",
        "instead", "login", "app", "row", "unless", "hub", "zone"}


def state_dir():
    return os.path.expanduser("~/.local/state/nightdrive")


def path():
    return os.path.join(state_dir(), "rules.json")


def removed_path():
    return os.path.join(state_dir(), "rules-removed.json")


def read(p=None, left_out=None):
    """The rules as the file has them now, without the lock: the broker's read. Broken or missing: none. A rule that
    can't be kept (the file edited by hand) is left out, and left_out (a list) gets a line that says why, as it does
    when the whole file can't be read."""
    out, p = [], p or path()
    try:
        every, broken = parse(p)
        broken = broken and f"{p} is {broken}"
    except Unreadable as e:
        every, broken = [], str(e)
    if broken and left_out is not None:
        left_out.append(f"every rule left out: {broken}")
    for i, r in enumerate(every):
        try:
            r = wire.clean(r)
            bad = problems(r) if isinstance(r, dict) else ["not an object"]
        except Exception as e:      # whatever a hand wrote there: one rule's fault never takes the rest, nor the bus
            bad = [repr(e)]
        if not bad:
            out.append(r)
        elif left_out is not None:
            name = r.get("id") or r.get("label") if isinstance(r, dict) else None
            left_out.append(f"rule {i + 1} ({str(name or 'no id')[:LABEL_MAX]}) left out: {'; '.join(bad)[:300]}")
    return out


def tell_bus():
    """{"op": "reload"} to the broker, without waiting long: it reads the file itself within a second anyway, but a
    rule written just before its signal (a reminder on waking, set as the lid closes) must already count."""
    import socket
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(0.3)
    try:
        s.connect(wire.stream_path())
        s.sendall(b'{"op":"reload"}\n')
        s.recv(64)
    except OSError:
        pass
    finally:
        s.close()


def problems(rule, now=None, tools=None):
    """What is wrong with a rule, as texts: [] when it may be kept. tools: registry's tools, to check a tool action's
    name and arguments (only when adding: the broker doesn't load them)."""
    out = [f"unknown key {k!r}" for k in sorted(set(rule) - KEYS)]
    if not isinstance(rule.get("id"), str) or not rule["id"]:
        out.append("id: text (rules add makes one when it is left out)")
    out += rules_match.problems(rule)
    out += rules_time.problems(rule)
    out += rules_wait.problems(rule)
    for key in ("do", "on_expire"):
        acts = rule.get(key, [] if key == "on_expire" else None)
        # A wait's do is empty: its waking is its cancel (rules_wait.py)
        empty_ok = key == "on_expire" or rules_wait.is_wait(rule)
        if not isinstance(acts, list) or (not empty_ok and not acts) or len(acts) > MAX_ACTIONS:
            out.append(f"{key}: a list of 1 to {MAX_ACTIONS} actions" if key == "do" else
                       f"on_expire: a list of at most {MAX_ACTIONS} actions")
            continue
        for a in acts:
            # A row's text (a reminder's, a wait's filled from its signal) may be long or empty: refused here, after it
            # was taken, it would only never come (#4686)
            a = actions.any_text(a) if rule.get("app") in APPS else a
            out += [f"{key}: {p}" for p in actions.problems(a, tools)]
    if "expires" in rule and not (isinstance(rule["expires"], (int, float)) and not isinstance(rule["expires"], bool)):
        out.append("expires: a Unix time")
    elif now is not None and rule.get("expires") is not None and rule["expires"] <= now:
        out.append("expires: already past")
    if rule.get("on_expire") and "expires" not in rule:
        out.append("on_expire needs expires")
    out += hold_problems(rule)
    if ("app" in rule or "row" in rule) and not (rule.get("app") in APPS and isinstance(rule.get("row"), dict)
                                                 and isinstance(rule["row"].get("id"), str) and rule["row"]["id"]):
        out.append(f"app and row go together: app {' or '.join(APPS)}, row its row, with an id")
    if rule.get("by", "user") not in BY:
        out.append(f"by: {' or '.join(BY)}")
    if not isinstance(rule.get("label", ""), str) or len(rule.get("label", "")) > LABEL_MAX:
        out.append(f"label: text, at most {LABEL_MAX} characters")
    for k in ("once", "instead", "login", "hub"):
        if not isinstance(rule.get(k, False), bool):
            out.append(f"{k}: true or false")
    if not isinstance(rule.get("zone", ""), str):
        out.append("zone: a time zone's name")
    if rule.get("hub") is True and not out:         # its form is right, which that check takes for granted
        import rules_hub
        out += rules_hub.check.problems(rules_hub.there(rule))
    return out


def hold_problems(rule):
    """A hold asks before a request happens (holds.py): only on a request, not with instead, not at expiry."""
    def holds(key):
        acts = rule.get(key)
        return isinstance(acts, list) and any(isinstance(a, dict) and a.get("type") == "hold" for a in acts)
    out = []
    if holds("do") and not (isinstance(rule.get("on"), str) and rule["on"].endswith(".request")):
        out.append("hold: only on a request (sleep.request, lock.request…), which it holds before it happens")
    if holds("do") and rule.get("instead"):
        out.append("hold and instead: one or the other (instead cancels the request, hold asks first)")
    if holds("do") and rule.get("for"):
        out.append("hold: not with for (a request is answered as it comes)")
    if holds("on_expire"):
        out.append("on_expire: no hold (nothing is asked then)")
    return out


def normalise(rule, now):
    """A rule as given, made whole: do as a list, an id, created, by. Not checked: problems() is."""
    r = dict(rule)
    for key in ("do", "on_expire"):
        if isinstance(r.get(key), dict):
            r[key] = [r[key]]
    r.setdefault("id", "r" + os.urandom(4).hex())
    r.setdefault("by", "user")
    r["created"] = r.get("created") if isinstance(r.get("created"), (int, float)) else round(now, 3)
    for key in ("if", "while", "on_expire", "hub"):
        if key in r and not r[key]:
            del r[key]
    if r.get("hub") is True:
        import rules_hub
        r = rules_hub.marked(r)
    return r


def add(rule, tools=None, now=None):
    """Adds a rule → (the rule as kept, []) or (None, problems)."""
    now = time.time() if now is None else now
    r = normalise(rule, now)
    bad = problems(r, now, tools)
    if bad:
        return None, bad
    with locked(path()) as rules:
        if len(rules) >= MAX_RULES:
            return None, [f"there are {MAX_RULES} rules already: remove some first"]
        if any(x["id"] == r["id"] for x in rules):
            return None, [f"a rule {r['id']} is there already"]
        rules.append(r)
    return r, []


def own(r):
    """Whether a rule is the user's own (Claude's too), which "remove all" means: not a row of schedule's, remind's or
    Mail's, nor the rule that clears a quick task (plugins/tasks/lib/quick_clear.py). Those have commands of their own."""
    return not r.get("app") and not str(r["id"]).startswith(QUICK)


def remove(rid, why="removed", now=None):
    """Takes rule rid (or "all": every one of the user's own) away, keeping each for restore → the rules removed. An
    unless rule's waits go with it (kept as "with RID", for its restore) and aren't counted among the removed."""
    now = time.time() if now is None else now
    with locked(path()) as rules:
        if rid == "all":
            mine = {r["id"] for r in rules if own(r)}
            # A wait whose once rule is gone already is all that is left of that rule: it goes as one
            gone = [r for r in rules if r["id"] in mine or rules_wait.is_wait(r)
                    and (r.get("row") or {}).get("rule") not in mine]
        else:
            gone = [r for r in rules if r["id"] == rid]
        waits = [w for g in gone for w in rules_wait.of_rule(rules, g["id"]) if w not in gone]
        if gone:
            # Kept before they leave the rules: a write that fails here loses none of them
            with locked(removed_path()) as kept:
                out = gone + waits
                kept[:] = [k for k in kept if k["id"] not in {g["id"] for g in out}]
                kept += [{**g, "removed": round(now, 3), "why": why} for g in gone]
                kept += [{**w, "removed": round(now, 3), "why": "with " + w["row"]["rule"]} for w in waits]
                # The last removals, each whole (one time is one removal): a rule with many waits, or "all" with many
                # rules, must come back as remove says
                last = list(dict.fromkeys(k.get("removed") for k in kept))[-KEEP_REMOVED:]
                kept[:] = [k for k in kept if k.get("removed") in last]
        rules[:] = [r for r in rules if r not in gone and r not in waits]
    return gone


def restore(rid, now=None):
    """A removed rule back as it was → (rule, []) or (None, problems): not one that has expired since."""
    now = time.time() if now is None else now
    kept = removed()
    r = next((k for k in kept if k["id"] == rid), None)
    if r is None:
        return None, [f"no removed rule {rid} (the last {KEEP_REMOVED} removals are kept)"]
    rule = {k: v for k, v in r.items() if k in KEYS}
    bad = problems(rule, now)
    if bad:
        return None, bad
    # Its waits, unless their time ran out meanwhile (their reminder is lost with the remove, as asked)
    with_it = [k for k in kept if k.get("why") == "with " + rid]
    waits = [{k: v for k, v in w.items() if k in KEYS} for w in with_it]
    waits = [w for w in waits if not problems(w, now)]
    with locked(path()) as rules:
        have = {x["id"] for x in rules}
        rules += [x for x in [rule] + waits if x["id"] not in have]
    # Only once they are back. Not one lock inside the other: remove takes them in the other order
    with locked(removed_path()) as kept:
        kept[:] = [k for k in kept if k != r and k not in with_it]
    return rule, []


def removed():
    with locked(removed_path()) as kept:
        return list(kept)
