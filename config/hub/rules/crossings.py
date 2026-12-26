"""The phone's comings and goings as the Hub's services see them (#5736), from the collection's files alone: which one a
reminder or a rule on a location hasn't had yet. No clock and no network of its own, as due.py.

Two files of a computer (HOST) have them, each location's latest only:
  places/HOST/DEVICE.json  the phone's own, left there as the computer didn't answer (Companion's protocol.md › Places);
                           the computer does it and takes it away once it is on
  came/HOST.json           the computer's word of one it heard itself, for its rules here (rules_hub.pass_on): a rule
                           marked for the Hub never runs there, and the phone tells the Hub nothing when the computer answers

The phone signs its crossings for the computer, which runs commands by them. Here they aren't checked: the key isn't on
the Hub, and who can write this collection could as well write a reminder or a rule that needs no crossing.

One coming home may be told three times: by the phone, by the computer's network, and by the computer again as it wakes.
What tells them apart is when the phone went out before it (left): a coming whose going is older than the last one had
here is that same one. AWAY and SAME are config/hypr/scripts/place_phone.py's, for the same reasons.
"""
import re

import rules_hub_check as check

AWAY = 10 * 60            # s out before coming back counts
SAME = 15 * 60            # s between two words of one crossing, when nothing says when the phone went
RETOLD = 2 * 3600         # s: the same for a leaving, when no coming between them is known (the phone doesn't say when it came)
LATER = 3600              # s after a crossing that a notification still goes
LATE = 10 * 60            # s after a crossing that a device is still switched: a phone just home may look for its network
FILE = re.compile(r"places/([A-Za-z0-9_-]{1,64})/[A-Za-z0-9_-]{1,64}\.json|came/([A-Za-z0-9_-]{1,64})\.json")


def when(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < 1e11


def fold(v):
    return v.strip().casefold() if isinstance(v, str) else ""


def read(files, passed_on=True):
    """{host: [{place, event, made, left, arrived}]}, oldest first; the ones back too soon to count left out.
    passed_on: the computers' came files too."""
    out = {}
    for path, d in files.items():
        m = FILE.fullmatch(path)
        got = d.get("places") if m and isinstance(d, dict) and (passed_on or m.group(1)) else None
        for place, c in got.items() if isinstance(got, dict) else ():
            if not isinstance(c, dict) or c.get("event") not in ("arrive", "leave") or not when(c.get("made")):
                continue
            left, arrived = (c.get(k) if when(c.get(k)) and c[k] <= c["made"] else None for k in ("left", "arrived"))
            if c["event"] == "arrive" and left is not None and c["made"] - left < AWAY:
                continue
            out.setdefault(m.group(1) or m.group(2), []).append(
                {"place": place, "event": c["event"], "made": c["made"], "left": left, "arrived": arrived})
    for rows in out.values():
        rows.sort(key=lambda c: c["made"])
    return out


def waited(w):
    """(event, place, since) of a reminder's waiting file that waits for a location, else None."""
    if not isinstance(w, dict) or w.get("on") not in ("arrive", "leave") or not fold(w.get("place")):
        return None
    return w["on"], fold(w["place"]), w["since"] if when(w.get("since")) else 0


def first(rows, waits):
    """The first of a computer's crossings that the reminder waits for, or None."""
    on, place, since = waits
    return next((c for c in rows if c["event"] == on and fold(c["place"]) == place and c["made"] >= since), None)


def again(c, last, came=None):
    """Whether the crossing is the one had at `last` (0: none yet), told by another or later. came: the phone's last known
    coming to that location, for a leaving that doesn't say it."""
    if not last:
        return False
    if c["made"] <= last:
        return True
    if c["event"] == "arrive":
        return c["left"] <= last if c["left"] is not None else c["made"] <= last + SAME
    if c["arrived"] is not None:
        return c["arrived"] <= last
    if came is not None and came > last:
        return False
    return c["made"] <= last + (SAME if came is None else RETOLD)


class Rules:
    """The rules that wait for a location, and which crossing each has had. A rule new here has none from before it, or
    marking one while at home would run it at once. At the service's start those of the last hour still count, as each run
    is noted on the Hub, but of a rule with a condition only the last LATE s: one that didn't hold leaves no note. A Hub
    out of reach (no files) forgets nothing, so what happened meanwhile counts once it is back."""

    def __init__(self):
        self.kept, self.rows = {}, {}      # rule → {goes, base, last}; host → its crossings
        self.came = {}                     # (host, location) → the phone's last known coming

    def load(self, files, rules, ran, now, starting):
        """rules: {HOST/ID: rule}, ran: {HOST/ID: its last run}."""
        self.rows, kept = read(files), {}
        for host, rows in self.rows.items():
            for c in rows:
                at = (host, fold(c["place"]))
                self.came[at] = max(self.came.get(at, 0), (c["made"] if c["event"] == "arrive" else c["arrived"]) or 0)
        if not files:
            return
        for key, r in rules.items():
            goes = check.location(r)
            if goes is None:
                continue
            old = self.kept.get(key)
            if old is None or old["goes"] != goes:
                made = r["created"] if when(r.get("created")) else 0
                old = {"goes": goes, "base": max(now - (LATE if r.get("while") else LATER), min(now, made)) if starting else now, "last": 0}
            kept[key] = dict(old, last=max(old["last"], ran.get(key, 0)))
        self.kept = kept

    def waiting(self):
        """[(rule, crossing)] not had yet, oldest first."""
        out = []
        for key, k in self.kept.items():
            event, place = k["goes"]
            out += [(key, c) for c in self.rows.get(key.partition("/")[0], ())
                    if (c["event"], fold(c["place"])) == (event, place) and c["made"] > k["base"] and not self.again(key, c)]
        return sorted(out, key=lambda x: x[1]["made"])

    def again(self, key, c):
        """Whether the rule has had this one: asked again as each is taken, as the one before may be the same."""
        return again(c, self.kept[key]["last"], self.came.get((key.partition("/")[0], fold(c["place"]))) or None)

    def had(self, key, c):
        self.kept[key]["last"] = max(self.kept[key]["last"], c["made"])
