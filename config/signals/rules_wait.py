"""A rule that fires when something does NOT happen in time (Dashboard #3793; the design: log 7270): "if they don't
answer in 3 days, remind me".

The rule says it with unless:
  {"on": "mail.sent", "unless": {"on": "mail.new", "if": [{"field": "thread", "op": "eq", "value": "{thread}"}],
   "within": 259200}, "do": [{"type": "remind", "text": "No reply: {subject}"}]}
When it fires it does nothing yet: it starts a wait. If unless's signal (its if holding) comes within `within` seconds
the wait is cancelled; else do runs. A {field} in unless's if values is the starting signal's, filled as the wait
starts: that is how a reply is told to belong to this message, without code.

A wait is a row in rules.json (rules_rows.py), as Mail's watches are (#3763), so it outlives a restart of the bus:
  {"id": "wait-<hex>", "app": "wait", "row": {"id": hex, "rule": the rule's id, "label": its label,
   "signal": the starting signal, "started": UNIX}, "on": unless's on, "if": its if filled, "do": [], "once": true, "expires": started + within,
   "on_expire": the rule's do filled, "by", "label"}
The broker writes it itself, under the rules lock, as the rule fires (begin): a reply a moment later must already find
it. Its waking is the cancel (cancel: the broker claims the row, no runner); its expiry runs the runner, which claims
the row too (actions.take_row), so of the two only one ever acts. A new start from the same rule with the same filled
conditions replaces the old wait: the time counts from the latest ("no reply in 3 days after my last message"; a
rule on backup.done unless backup.done is a watchdog).
"""
import copy, json, os

import actions
import rules_match
import rules_store

APP = "wait"
PREFIX = "wait-"
WITHIN_MAX = 90 * 24 * 3600
WAITS_MAX = 100           # per rule: one busy topic mustn't fill the rules file
SIGNAL_MAX = 8000         # bytes of the starting signal kept in the row; a bigger one keeps its envelope only
UNLESS_KEYS = {"on", "if", "within"}


def problems(rule):
    """What is wrong with a rule's unless, as texts ([] without one)."""
    if "unless" not in rule:
        return []
    u = rule["unless"]
    if not isinstance(u, dict):
        return ["unless: {on, if, within}"]
    out = [f"unless: unknown key {k!r}" for k in sorted(set(u) - UNLESS_KEYS)]
    out += ["unless: " + p for p in rules_match.problems({"on": u.get("on"), "if": u.get("if", [])})]
    w = u.get("within")
    if isinstance(w, bool) or not isinstance(w, int) or not 1 <= w <= WITHIN_MAX:
        out.append(f"unless: within is the seconds to wait, 1 to {WITHIN_MAX} (90 days)")
    acts = rule.get("do") if isinstance(rule.get("do"), list) else []
    if any(isinstance(a, dict) and a.get("type") == "hold" for a in acts):
        out.append("unless: no hold (a request is answered as it comes, not days later)")
    for k in ("for", "instead"):
        if rule.get(k):
            out.append(f"unless: not with {k}")
    if rule.get("app"):
        out.append("unless: not on a row's rule")
    return out


def is_wait(rule):
    return rule.get("app") == APP


def fill_cond(c, msg):
    """A condition with the starting signal's {field}s in its text values (a list's too)."""
    c = dict(c)
    v = c.get("value")
    if isinstance(v, str):
        c["value"] = actions.fill(v, msg)
    elif isinstance(v, list):
        c["value"] = [actions.fill(x, msg) if isinstance(x, str) else x for x in v]
    return c


def kept_signal(msg):
    if len(json.dumps(msg, ensure_ascii=False)) <= SIGNAL_MAX:
        return copy.deepcopy(msg)
    return {k: v for k, v in msg.items() if k != "data"}


def wait_of(rule, msg, now):
    """The wait this firing of rule starts (module docstring), not yet kept."""
    u = rule["unless"]
    hexid = os.urandom(4).hex()
    w = {"id": PREFIX + hexid, "app": APP, "on": u["on"], "do": [], "once": True,
         "row": {"id": hexid, "rule": rule["id"], "label": rule.get("label", ""), "signal": kept_signal(msg),
                 "started": round(now, 3)},
         "expires": round(now + u["within"], 3),
         "on_expire": [actions.filled(a, msg) for a in rule["do"]],
         "by": rule.get("by", "user"),
         "label": ("Waiting: " + (rule.get("label") or rule["on"]))[:rules_store.LABEL_MAX],
         "created": round(now, 3)}
    if u.get("if"):
        w["if"] = [fill_cond(c, msg) for c in u["if"]]
    return w


def same(a, b):
    return a["row"]["rule"] == b["row"]["rule"] and a["on"] == b["on"] and a.get("if", []) == b.get("if", [])


def begin(p, rule, msg, now):
    """Starts a wait for this firing of rule, written to file p under its lock → (the wait, the ones it replaced), or
    (None, []) when the rule has WAITS_MAX waiting already. A once rule leaves the file in the same write."""
    w = wait_of(rule, msg, now)
    with rules_store.locked(p) as rules:
        old = [r for r in rules if is_wait(r) and same(r, w)]
        mine = [r for r in rules if is_wait(r) and r["row"].get("rule") == rule["id"] and r not in old]
        if len(mine) >= WAITS_MAX:
            return None, []
        rules[:] = [r for r in rules if r not in old and not (rule.get("once") and r["id"] == rule["id"])]
        rules.append(w)
    return w, old


def cancel(p, wait_id):
    """The wait out of file p (its awaited signal came) → True when this call took it; False when its expiry's runner,
    or a remove, had it first."""
    with rules_store.locked(p) as rules:
        took = [r for r in rules if r["id"] == wait_id and is_wait(r)]
        rules[:] = [r for r in rules if r not in took]
    return bool(took)


def of_rule(rules, rid):
    """The waits rule rid started."""
    return [r for r in rules if is_wait(r) and isinstance(r.get("row"), dict) and r["row"].get("rule") == rid]
