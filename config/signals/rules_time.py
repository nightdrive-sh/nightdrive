"""Rules that time decides (Dashboard #3752; Jari 27.11., log 7202): a time of day that comes again, and conditions
that must hold for a while. Both run in the broker's once-a-second tick, with no timer units.

- Clock: {"on": "clock", "at": "18:00", "days": ["sun"]} fires at 18:00 each Sunday (days left out: every day). A
  time the computer slept over fires as it wakes if it is under LATE_MAX late, else it is let go: Sunday's summary on
  Tuesday helps nobody. The rule's signal is {"t": "clock", "data": {"at": "18:00", "day": "sun", "late": seconds}};
  it passes the bus only as rule.fired. Local time, so a daylight saving change keeps 18:00 at 18:00.
- For: {"on": "session.status", "while": [{"topic": "session.status", "key": "ID", "field": "status", "op": "eq",
  "value": "waiting"}], "for": 600} fires once its on, if and while have held for 600 s on end: a signal on its on
  topic that matches starts the count, and one on its on or while topics that no longer does stops it. It fires once
  per such stretch (once more only after the conditions broke and held again).
"""
import datetime

import rules_match

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
LATE_MAX = 3600            # s: a clock time slept over still fires on waking when this little late
FOR_MAX = 7 * 24 * 3600


def clock_problems(rule):
    out = []
    at = rule.get("at")
    try:
        h, m = (int(x) for x in str(at).split(":"))
        ok = 0 <= h < 24 and 0 <= m < 60 and len(str(at).split(":")[1]) == 2
    except ValueError:
        ok = False
    if not ok:
        out.append(f"at {at!r}: a time of day, HH:MM")
    days = rule.get("days", list(DAYS))
    if not isinstance(days, list) or not days or any(d not in DAYS for d in days):
        out.append(f"days: a list of {', '.join(DAYS)}")
    if rule.get("if"):
        out.append("a clock rule has no if (use days, or while for a state)")
    return out


def problems(rule):
    """What is wrong with a rule's at, days and for."""
    out = []
    if rule.get("on") == "clock":
        out += clock_problems(rule)
    elif "at" in rule or "days" in rule:
        out.append('at and days go with on: "clock"')
    if "for" in rule:
        f = rule["for"]
        if isinstance(f, bool) or not isinstance(f, int) or not 1 <= f <= FOR_MAX:
            out.append(f"for: seconds the conditions must hold, 1 to {FOR_MAX}")
        if rule.get("on") == "clock" or "*" in str(rule.get("on", "")):
            out.append("for goes with one topic in on (a state's), not clock or a pattern")
    return out


def next_time(rule, after):
    """The next moment (Unix time) after `after` at which a clock rule is due."""
    h, m = (int(x) for x in rule["at"].split(":"))
    days = set(rule.get("days", DAYS))
    d = datetime.datetime.fromtimestamp(after)
    for i in range(8):
        day = (d + datetime.timedelta(days=i)).date()
        at = datetime.datetime(day.year, day.month, day.day, h, m)
        if at.timestamp() > after and DAYS[day.weekday()] in days:
            return at.timestamp()
    return None


class Clock:
    def __init__(self):
        self.due = {}          # rule id → when it is next due

    def load(self, rules, now):
        """The clock rules after a reload: a rule kept keeps its due time, a new one counts from now."""
        self.rules = {r["id"]: r for r in rules if r.get("on") == "clock"}
        self.due = {rid: self.due.get(rid) or next_time(r, now) for rid, r in self.rules.items()}

    def tick(self, now):
        """[(rule, signal)] of those due now; each is set to its next time."""
        out = []
        for rid, at in list(self.due.items()):
            if at is None or at > now:
                continue
            r = self.rules[rid]
            self.due[rid] = next_time(r, now)
            late = now - at
            if late <= LATE_MAX:
                day = DAYS[datetime.datetime.fromtimestamp(at).weekday()]
                out.append((r, {"t": "clock", "kind": "event", "src": "signals", "id": f"{rid}-{int(at)}",
                                "data": {"at": r["at"], "day": day, "late": int(late)}}))
        return out


class Durations:
    def __init__(self):
        self.rules, self.watch, self.armed = {}, {}, {}

    def load(self, rules):
        self.rules = {r["id"]: r for r in rules if "for" in r}
        self.watch = {}             # topic → the for rules it concerns (their on and while topics)
        for r in self.rules.values():
            for t in {r["on"], *(c["topic"] for c in r.get("while", ()))}:
                self.watch.setdefault(t, []).append(r)
        self.armed = {rid: v for rid, v in self.armed.items() if rid in self.rules}

    def on_signal(self, msg, current, now):
        for r in self.watch.get(msg["t"], ()):
            rid = r["id"]
            if msg["t"] == r["on"]:
                if rules_match.matches(r, msg, current):
                    self.armed.setdefault(rid, (now + r["for"], msg))
                else:
                    self.armed.pop(rid, None)
            elif rid in self.armed and not all(
                    rules_match.holds(c["op"], rules_match.field_of(current(c["topic"], c.get("key", "")) or {},
                                                                    c["field"]), c.get("value"))
                    for c in r.get("while", ())):
                self.armed.pop(rid, None)

    def tick(self, now):
        """[(rule, the signal that started its count)] whose conditions have now held long enough."""
        out = []
        for rid, (at, msg) in list(self.armed.items()):
            if at <= now:
                self.armed[rid] = (float("inf"), msg)      # fired: not again until the conditions break
                out.append((self.rules[rid], msg))
        return out
