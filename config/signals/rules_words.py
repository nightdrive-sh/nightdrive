"""A rule in words, for the card Claude's rules_add shows before the rule is made (Dashboard #3755): the whole rule,
nothing left out, as the user reads it ("When the screen is unlocked, while you are at home"). `nightdrive rules add
--card --rule JSON` prints these rows as a JSON object, label → text (config/mcp/confirm.py › facts); the card shows
the rule's JSON under them too.
"""
import datetime, json, re

import phone_notify
import rules_hub
import rules_hub_check
import rules_time

OPS = {"eq": "is", "ne": "is not", "contains": "contains", "glob": "matches", "in": "is one of", "lt": "is below",
       "le": "is at most", "gt": "is above", "ge": "is at least"}


def value(v):
    return json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else f"“{v}”"


def condition(c):
    """One if or while condition in words: “from contains “matti””, “place.current: place is “home””."""
    field = {"@key": "its key", "@src": "its sender", "@topic": "its topic"}.get(c["field"], c["field"])
    if c["field"] == "@ts" and c["op"] in ("ge", "gt") and rules_time_ok(c.get("value")):
        return "not before " + datetime.datetime.fromtimestamp(c["value"]).strftime("%a %Y-%m-%d %H:%M")
    if c["op"] == "exists":
        said = f"{field} is there" if c.get("value", True) else f"{field} isn't there"
    else:
        said = f"{field} {OPS[c['op']]} {value(c.get('value'))}"
    if "topic" in c:
        return f"{c['topic']}{'@' + c['key'] if c.get('key') else ''}: {said}"
    return said


def rules_time_ok(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def when(rule, catalogue):
    """What fires it: the signal and what it means, or the time of day."""
    if rule["on"] == "clock":
        days = rule.get("days", list(rules_time.DAYS))
        return f"At {rule['at']} " + ("every day" if len(days) == 7 else "on " + ", ".join(days))
    e = catalogue.get(rule["on"])
    if e is None:
        return f"{rule['on']} (not in the catalogue: a pattern, or a script's own)"
    meaning = e["summary"][:1].lower() + e["summary"][1:].rstrip(".")
    return f"{rule['on']} ({meaning})"


def action(a, tools):
    t = a["type"]
    if t == "notify":
        where = " on your phone and on this computer" if a.get("phone") else ""
        return f"Notification{where}: {a['title']}" + (f" — {a['body']}" if a.get("body") else "")
    if t == "alarm":
        return f"Alarm (a card and a sound until acknowledged): {a.get('title', '') + ': ' if a.get('title') else ''}" \
               f"{a['text']}"
    if t == "remind":
        return f"Reminder banner: {a['text']}"
    if t == "claude":
        return f"Message to Claude ({'session ' + a['to'] if a.get('to') else 'a new session'}): {a['text']}"
    if t == "run":
        return "Runs the command: " + " ".join(a["argv"])
    if t == "hold":
        return f"Holds it with a card, Continue or Cancel: {a['text']}"
    if t == "tool":
        tool = (tools or {}).get(a["tool"])
        title = f"{tool.spec.get('title') or a['tool']} ({a['tool']})" if tool else a["tool"]
        args = ", ".join(f"{k} {value(v)}" for k, v in a.get("args", {}).items())
        return f"{title}" + (f": {args}" if args else "")
    return json.dumps(a, ensure_ascii=False)


def span(n):
    """Seconds as one says them: 3 days, 2 h, 90 s."""
    for unit, size in (("days", 86400), ("h", 3600), ("min", 60)):
        if n >= size and n % size == 0:
            return f"{n // size} {unit if n != size or unit != 'days' else 'day'}"
    return f"{n} s"


DOOR = re.compile(r"door|gate|garage|lock|latch|ovi|portti|lukko|autotalli")


def doors(rule):
    """The relays a Hub's rule switches whose id may be a door's: no state tells what a relay does, so the user is told
    (as Home Assistant's own card does, plugins/home-assistant/lib/opens.py)."""
    ids = [a["args"]["entity"] for a in rule["do"] if a["type"] == "tool" and a["tool"] == rules_hub_check.SET]
    return [i for i in ids if i.partition(".")[0] in ("switch", "button", "input_button", "input_boolean")
            and DOOR.search(i.partition(".")[2])]


def rows(rule, catalogue, tools=None, now=None):
    """The card's rows for a rule (made whole by rules_store.normalise): label → text."""
    rule = rules_hub.there(rule) if rule.get("hub") else rule
    out = {"Name": rule.get("label") or rule["on"], "When": when(rule, catalogue)}
    if rule.get("if"):
        out["Only if"] = "\n".join(condition(c) for c in rule["if"])
    if rule.get("while"):
        out["While"] = "\n".join(condition(c) for c in rule["while"])
    if rule.get("for"):
        out["Held for"] = f"{rule['for']} s, the conditions true all along"
    if rule.get("unless"):
        u = rule["unless"]
        said = when({"on": u["on"]}, catalogue) + "".join(f"\n  where {condition(c)}" for c in u.get("if", []))
        out["Unless"] = (f"{said}\ncomes within {span(u['within'])}: then nothing happens. "
                         "{fields} are the first signal's")
    out["Does"] = "\n".join(f"{i}. {action(a, tools)}" for i, a in enumerate(rule["do"], 1)) + (
        f"\n(only after {span(rule['unless']['within'])} without it)" if rule.get("unless") else "")
    if phone_notify.wanted(rule):
        out["On your phone"] = ("Also while you are at the computer, but not while it sleeps or is off, nor in Do Not "
                                "Disturb")
    if rule.get("instead"):
        out["Instead"] = ("The request doesn't happen: these do instead" if rule["on"].endswith(".request") else
                          "Nightdrive's own notification for it doesn't show")
    if rule.get("login"):
        out["At login"] = "Fires on how things stand as you log in too, not only on a change"
    if rule.get("hub"):
        out["Runs on"] = ("The Hub's machine, also with this computer off, and never on this computer. Notifications go "
                          "to your phone") + (f". The time is {rule['zone']}'s" if rule.get("zone") else "") + "".join(
            f"\n{x}'s name says a door, gate or lock: this may open or unlock it" for x in doors(rule))
    out["How often"] = "Once, then the rule is removed" if rule.get("once") else "Every time it comes"
    if rule.get("expires"):
        at = datetime.datetime.fromtimestamp(rule["expires"]).strftime("%a %Y-%m-%d %H:%M")
        out["Until"] = at + (": then " + "; ".join(action(a, tools) for a in rule["on_expire"])
                             if rule.get("on_expire") else ", then it is removed")
    return out
