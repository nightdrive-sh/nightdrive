"""Which rules a signal fires (Dashboard #3747 › Säännöt, #3752): field comparisons, never code.

A rule (rules_store.py) has
  on      a topic or pattern (mail.new, mail.*, *.request)
  if      [{field, op, value}]: the signal's own fields, all of which must hold
  while   [{topic, key?, field, op, value}]: states that must hold as the signal comes (the bus's latest value of
          place.current; history.current()), so "when the computer is unlocked at home" is on unlock, while
          place.current place eq home. A state the bus hasn't seen yet doesn't hold. With no key, a while on the
          signal's own topic reads the signal's own key (session.status's id: the session that changed, #4687);
          on another topic, the state with no key.
A field is a data field by name (from, percent), a dotted path into one (device.name), or one of the signal's own
fields: @key, @src, @topic, @ts (its Unix time: `@ts ge …` is "not before then"). Missing, it doesn't hold, but for `exists`.

ops: eq, ne, contains, glob, in (value a list), lt, le, gt, ge, exists (value true or false). Text compares without
case (a place, a name as one says it); lt…ge compare numbers, a number in text too. A rule's conditions are checked
when it is added (problems()), so the broker never meets a bad one.

Rules are indexed by topic, so a signal looks only at the rules for its topic and those with a pattern: 200 rules cost
a signal well under a millisecond (rules_test.py).
"""
import fnmatch

import wire

OPS = ("eq", "ne", "contains", "glob", "in", "lt", "le", "gt", "ge", "exists")
ENVELOPE = {"@key": "key", "@src": "src", "@topic": "t", "@ts": "ts"}
MISSING = object()


def field_of(msg, field):
    """The value a condition's field names in a signal, or MISSING."""
    if field in ENVELOPE:
        return msg.get(ENVELOPE[field], MISSING)
    v = msg.get("data", {})
    for part in field.split("."):
        if not isinstance(v, dict) or part not in v:
            return MISSING
        v = v[part]
    return v


def number(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fold(v):
    return v.casefold() if isinstance(v, str) else v


def holds(op, have, want):
    """One comparison: have is the signal's value (or MISSING), want the rule's."""
    if op == "exists":
        return (have is not MISSING) == bool(want)
    if have is MISSING:
        return False
    if op in ("eq", "ne"):
        if isinstance(have, bool) or isinstance(want, bool):     # True is not 1 here, nor "true"
            same = type(have) is type(want) and have == want
        else:
            same = fold(have) == fold(want) or (number(have) is not None and number(have) == number(want))
        return same if op == "eq" else not same
    if op == "contains":
        if isinstance(have, list):
            return any(fold(x) == fold(want) for x in have)
        return isinstance(have, str) and fold(str(want)) in have.casefold()
    if op == "glob":
        return isinstance(have, str) and fnmatch.fnmatchcase(have.casefold(), str(want).casefold())
    if op == "in":
        return any(fold(have) == fold(x) for x in want)
    a, b = number(have), number(want)
    if a is None or b is None:
        return False
    return {"lt": a < b, "le": a <= b, "gt": a > b, "ge": a >= b}[op]


def condition_problems(c, kind):
    """What is wrong with one if or while condition, as texts."""
    if not isinstance(c, dict):
        return [f"{kind}: each condition is {{field, op, value}}"]
    out = []
    allowed = {"field", "op", "value"} | ({"topic", "key"} if kind == "while" else set())
    out += [f"{kind}: unknown key {k!r}" for k in sorted(set(c) - allowed)]
    f = c.get("field")
    if not isinstance(f, str) or not f or (f.startswith("@") and f not in ENVELOPE):
        out.append(f"{kind}: field is a data field's name, a dotted path, or {', '.join(ENVELOPE)}")
    op = c.get("op")
    if op not in OPS:
        out.append(f"{kind}: op {op!r}: one of {', '.join(OPS)}")
    elif "value" not in c and op != "exists":
        out.append(f"{kind}: {op} needs a value")
    elif op == "in" and not isinstance(c.get("value"), list):
        out.append(f"{kind}: in takes a list")
    elif op in ("lt", "le", "gt", "ge") and number(c.get("value")) is None:
        out.append(f"{kind}: {op} takes a number")
    elif isinstance(c.get("value"), (dict,)):
        out.append(f"{kind}: a value is text, a number, true/false or (for in) a list")
    if kind == "while":
        if not wire.valid_topic(c.get("topic")):
            out.append(f"while: topic {c.get('topic')!r}: a state's topic (place.current)")
        if "key" in c and not isinstance(c["key"], str):
            out.append("while: key is text")
    return out


def problems(rule):
    """What is wrong with a rule's on, if and while (rules_store checks the rest)."""
    out = []
    on = rule.get("on")
    if not wire.valid_pattern(on):
        out.append(f"on {on!r}: a topic or a pattern (mail.new, mail.*)")
    for kind in ("if", "while"):
        conds = rule.get(kind, [])
        if not isinstance(conds, list):
            out.append(f"{kind}: a list of conditions")
            continue
        for c in conds:
            out += condition_problems(c, kind)
    return out


def state_key(c, topic, key):
    """The key a while condition reads: its own, else the signal's when it names the signal's topic (a keyed state:
    `session.status --while 'session.status status eq waiting'` means that session), else none."""
    if "key" in c:
        return c["key"]
    return key if c["topic"] == topic else ""


def while_holds(rule, topic, key, current):
    """Whether all of rule's while conditions hold now, for a signal of topic and key."""
    for c in rule.get("while", ()):
        state = current(c["topic"], state_key(c, topic, key))
        if state is None or not holds(c["op"], field_of(state, c["field"]), c.get("value")):
            return False
    return True


def matches(rule, msg, current):
    """Whether rule fires for msg; current(topic, key) gives a state's latest signal (History.current)."""
    for c in rule.get("if", ()):
        if not holds(c["op"], field_of(msg, c["field"]), c.get("value")):
            return False
    return while_holds(rule, msg["t"], msg.get("key", ""), current)


class Index:
    """Rules by topic: exact ones in a dict, patterned ones in a short list matched word by word. The ones time decides
    (on clock, or with for: rules_time.py) aren't in it."""

    def __init__(self, rules):
        self.exact, self.patterned = {}, []
        for r in rules:
            if r["on"] == "clock" or "for" in r:
                continue
            if "*" in r["on"]:
                self.patterned.append((wire.matcher([r["on"]]), r))
            else:
                self.exact.setdefault(r["on"], []).append(r)

    def candidates(self, topic):
        out = list(self.exact.get(topic, ()))
        out += [r for m, r in self.patterned if m(topic)]
        return out

    def fired(self, msg, current):
        """The rules msg fires, in the order they were added."""
        hits = [r for r in self.candidates(msg["t"]) if matches(r, msg, current)]
        hits.sort(key=lambda r: number(r.get("created")) or 0)     # a file edited by hand may have anything there
        return hits
