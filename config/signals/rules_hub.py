"""This computer's side of the rules the Hub's machine runs (#5735, plan #3779): a rule with "hub": true is never run by
the bus here (rules_engine.live), so nothing happens twice, and the Hub's service runs it with the computer off. What
such a rule may be: rules_hub_check.py.

In the Hub's collection `remind`, beside the reminders (remind_hub.py), whose mirror and leaving take these along:
  rules/HOST/ID.json   the rule, by this computer; gone once the rule or its mark is
  ran/HOST/ID.json     {id, at, error?}: when the Hub ran it last, and what didn't go; taken away there after the rule
service.json says what is there: rules (the service knows rules; one set up before #5735 doesn't) and ha (the service
that has Home Assistant's token: rules_ha_setup.py).

- A once rule that ran there leaves the file here at the next sync (finish), as one that fired here does.
- A clock rule keeps the time zone it was made in (zone): the lights at home go at home's time, wherever the computer
  and the Hub are.
"""
import os
import time

import remind_hub
import rules_hub_check as check

phones = remind_hub.phones
SETUP = "nightdrive hub setup %s rules %s"


def zone():
    """This computer's time zone by name, or "" when it can't be told."""
    if os.environ.get("TZ"):
        return os.environ["TZ"].lstrip(":")         # what localtime goes by, over the machine's
    try:
        return os.readlink("/etc/localtime").split("zoneinfo/", 1)[1]
    except (OSError, IndexError):
        return ""


def marked(rule):
    """The rule as it is kept: with its zone when it goes by the clock, and none without the mark."""
    r = {k: v for k, v in rule.items() if k not in ("hub", "zone")}
    if not rule.get("hub"):
        return r
    z = rule.get("zone") or zone()
    return {**r, "hub": True, **({"zone": z} if rule.get("on") == "clock" and z else {})}


def where():
    s = remind_hub.service().get("setup")
    w = s.get("where") if isinstance(s, dict) else None
    return w if isinstance(w, str) and w != "here" else "USER@HOST"


def has_home():
    ha = remind_hub.service().get("ha")
    return remind_hub.on() and isinstance(ha, dict) and bool(ha.get("service"))


def missing(rule):
    """Why the Hub doesn't run this rule now, with what puts it right; "" when it does."""
    if not remind_hub.on():
        return "The Hub runs no rules yet: " + SETUP % ("USER@HOST", "on")
    if not remind_hub.service().get("rules"):
        return "The Hub's service is from before rules: " + SETUP % (where(), "update")
    if check.needs_home(rule) and not has_home():
        return "The Hub has no Home Assistant yet: " + SETUP % (where(), "ha on")
    return ""


def wants(rule):
    return bool(rule.get("hub")) and isinstance(rule.get("id"), str) and bool(phones.REMIND_ID.fullmatch(rule["id"]))


def mirror(rules):
    """rules/HOST made the rules' (under the rules' lock, remind_hub.mirror's) → whether anything changed."""
    rows = {r["id"]: r for r in rules if wants(r)} if remind_hub.on() else {}
    changed = False
    for rid, r in rows.items():
        changed |= phones.write(remind_hub.file("rules", rid), r)
    for rid in remind_hub.ids("rules"):
        if rid not in rows:
            changed |= remind_hub.drop("rules", rid)
    return changed


def ran(rid):
    """The Hub's word of the rule's last run: {at, error?}, {} when it hasn't run."""
    if not phones.REMIND_ID.fullmatch(str(rid)):
        return {}
    d = phones.read(remind_hub.file("ran", rid), {})
    return {k: v for k, v in d.items() if k == "at" and remind_hub.number(v) or k == "error" and isinstance(v, str)}


def finish():
    """After a sync: the once rules the Hub has run leave the file here."""
    import rules_store
    done = [rid for rid in remind_hub.ids("ran") if ran(rid).get("at")]
    if done:
        for r in rules_store.read():
            if r["id"] in done and r.get("once") and r.get("hub"):
                rules_store.remove(r["id"], why="fired")


def seen(rule):
    """What the lists say of a marked rule: {missing?, at?, error?}."""
    why = missing(rule)
    return {**({"missing": why} if why else {}), **ran(rule["id"])}


def listed(rule):
    """The rule for the lists: a marked one with on_hub (seen), and one the Hub could run with could_hub ({missing?}), which
    is what offers the mark in Settings and the launcher: not one that can't move, nor any without the Hub's service."""
    if rule.get("hub"):
        return {**rule, "on_hub": seen(rule)}
    if not remind_hub.on() or rule.get("hidden") or check.problems(rule):
        return rule
    why = missing(rule)
    return {**rule, "could_hub": {"missing": why} if why else {}}


def said(rule):
    """seen in a line, for a terminal."""
    s = seen(rule)
    if s.get("missing"):
        return "on the Hub, but not now. " + s["missing"]
    if not s.get("at"):
        return "on the Hub"
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(s["at"]))
    return f"on the Hub, last {at}" + (f": failed, {s['error']}" if s.get("error") else "")


def mark(rid, on):
    """Rule rid moved to the Hub, or back to this computer → (the rule, []) or (None, why not)."""
    import rules_store
    with rules_store.locked(rules_store.path()) as rules:
        i = next((i for i, r in enumerate(rules) if r["id"] == rid), None)
        if i is None or not rules_store.own(rules[i]):
            return None, [f"no rule {rid} of your own (rules list)"]
        r = marked({**rules[i], "hub": on})
        bad = rules_store.problems(r) if on else []
        why = missing(r) if on and not bad else ""
        if bad or why:
            return None, bad or [why]
        rules[i] = r
    return r, []
