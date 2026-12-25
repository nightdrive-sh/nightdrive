"""The rules that run on the Hub's machine (#5735; the computer's side: config/signals/rules_hub.py), which their
computers never run themselves. Two services have one of these: server.py runs the rules of a time and a notification,
home.py those that need Home Assistant, so its token stays out of the first.

It is the bus's engine (rules_engine.py) cut to what such a rule may be, on the same matching and counting
(rules_match.py, rules_time.py):
- A clock rule goes by its own zone. One whose time passed while this was starting still runs when it is under LATE s
  late, else it is let go: nothing here turns a device on hours late.
- A state's first value is how things stand, not a change. One that goes unavailable and comes back as it was (Home
  Assistant started again) hasn't changed either, but going unavailable is a change a rule may wait for.
- Home Assistant out of reach: its changes are missed, and a condition can't be asked. A change found within LATE s of
  the loss counts, an older one is how things stand. A `for` whose time passed meanwhile still tells the phone, but
  switches nothing.
- Each run is noted on the Hub, ran/HOST/ID.json, for the computer's lists, for a once rule's leaving, and so that a
  restart doesn't run it again. The Hub out of reach doesn't stop a rule: the note goes when it can.
- What fails is told on the phones of the rule's computer, once: the same failure of a rule again only a day later.
  A notification that reached no phone is tried again for LATER s, as it does no harm late.
"""
import re
import threading
import time
import traceback
import zoneinfo

import client as hubclient
import due
import fill
import phones
import rules_hub_check as check
import rules_match
import rules_rate
import rules_time
from shelf import log

LATE = 120                # s
LATER = 3600
AGAIN = 60                # s between tries of a notification
TOLD = 24 * 3600          # s before the same failure is told again
SAVE_AGAIN = 30           # s between tries to note a run
IDLE = 60                 # s: the longest wait, so a clock set right is noticed
FAULT = 10                # s after a fault, so one that comes again doesn't fill the log
MOST = 200                # rules
FILE = re.compile(r"(rules|ran)/([A-Za-z0-9_-]{1,64})/([A-Za-z0-9_-]{1,64})\.json")
GONE = ("unavailable", "unknown")


def number(v):
    return v if due.number(v) else 0


def zone(rule):
    """The zone the rule was made in, or this machine's when it can't be told (None)."""
    try:
        return zoneinfo.ZoneInfo(rule["zone"]) if rule.get("zone") else None
    except (ValueError, OSError, zoneinfo.ZoneInfoNotFoundError):
        return None


def stale(files):
    """The notes of rules that are gone, for the Hub to take away."""
    return [p for p in files if p.startswith("ran/") and "rules/" + p[4:] not in files]


class Runner:
    def __init__(self, write, send=None, home=None, clock=time.time):
        """write(path, data): onto the Hub. send: phones.Pushes'. home: Home Assistant (ha.Home), None for the rules
        that don't need it."""
        self.write, self.home, self.clock = write, home, clock
        self.lock, self.news = threading.Lock(), threading.Event()
        self.inbox, self.files = None, {}
        self.pushes = phones.Pushes(lambda: due.push_files(self.files), send, who="rules")
        self.rules, self.index, self.durations = {}, rules_match.Index([]), rules_time.Durations()
        self.due = {}            # rule → (its at, days and zone, when it is next due)
        self.first = True
        self.said = {}           # a file left out → why, for the log once
        self.spent, self.rate = set(), rules_rate.Rate()
        self.states, self.real, self.held = {}, {}, {}      # entity → its signal; its last real state; counts it stopped
        self.lost = clock()      # since when Home Assistant's states aren't known, None while they are
        self.notes, self.save_at = {}, 0
        self.unsent, self.told = [], {}

    # What the other thread gives

    def give(self, files):
        """The collection's files now, {} for a service that isn't the one to run them."""
        with self.lock:
            self.inbox = dict(files)
        self.news.set()

    def take_in(self):
        with self.lock:
            files, self.inbox = self.inbox, None
            self.news.clear()
        if files is not None:
            self.load(files)

    def load(self, files):
        self.files, now = files, self.clock()
        rules, ran = {}, {}
        for path, d in sorted(files.items()):
            m = FILE.fullmatch(path)
            if not m:
                continue
            key = m.group(2) + "/" + m.group(3)
            if m.group(1) == "ran":
                ran[key] = number(d.get("at")) if isinstance(d, dict) else 0
                continue
            why = check.whole(d)
            if not why and (d.get("hub") is not True or d.get("id") != m.group(3)):
                why = ["not a rule for the Hub"]
            if why:
                if self.said.get(path) != why:
                    log("%s left out: %s" % (path, "; ".join(why)[:300]))
                self.said[path] = why
            elif check.needs_home(d) == (self.home is not None) and len(rules) < MOST:
                rules[key] = dict(d, id=key)
        self.spent = {k for k in self.spent if k in rules} | {k for k, r in rules.items() if r.get("once") and ran.get(k)}
        self.rules = {k: r for k, r in rules.items() if k not in self.spent}
        live = list(self.rules.values())
        self.index = rules_match.Index(live)
        self.durations.load(live)
        clocks = {}
        for key, r in self.rules.items():
            if r["on"] != "clock":
                continue
            goes = (r["at"], tuple(r.get("days", ())), r.get("zone"))
            if key in self.due and self.due[key][0] == goes:
                clocks[key] = self.due[key]
                continue
            after = max(now - LATE, min(now, number(r.get("created"))), ran.get(key, 0)) if self.first else now
            clocks[key] = (goes, rules_time.next_time(r, after, zone(r)))
        self.due = clocks
        wanted = set(self.entities())
        self.states = {e: m for e, m in self.states.items() if e in wanted}
        if files:
            self.first = False

    def entities(self):
        return sorted({e for r in self.rules.values() for e in check.entities(r)})

    # Home Assistant's states

    def current(self, topic, key=""):
        return self.states.get(key.lower()) if topic == check.TOPIC else None

    def lose(self):
        """Home Assistant went out of reach."""
        if self.lost is None:
            self.lost = self.clock()

    def came(self, rows):
        """What Home Assistant told (ha.poll's rows): after a loss, how things stand; else changes."""
        now = self.clock()
        long_gone = self.lost is not None and now - self.lost > LATE
        new = False
        for eid, state, name, since in rows:
            if long_gone or eid not in self.states:
                new = self.stands(eid, state, name, number(since) or now) or new
            else:
                self.changed(eid, state, name)
        self.lost = None
        if new:
            # The counts of what holds already, each from its own time (one long past it counts as done)
            self.durations.restored(list(self.states.values()), self.current, now)

    def signal(self, eid, state, name, ts):
        had = self.states.get(eid)
        old = had["data"]["state"] if had else ""
        if old in GONE:
            old = self.real.get(eid, old)
        self.states[eid] = {"t": check.TOPIC, "kind": "state", "src": "home-assistant", "key": eid, "ts": ts,
                            "data": {"entity": eid, "state": state, "old": old,
                                     "name": name or (had["data"]["name"] if had else eid)}}
        return self.states[eid]

    def stands(self, eid, state, name, ts):
        """→ whether it is news: not what was known."""
        had = self.states.get(eid)
        if had and had["data"]["state"] == state:
            return False
        self.signal(eid, state, name, ts)
        if state not in GONE:
            self.real[eid] = state
        self.held.pop(eid, None)
        self.stop_counts(lambda key: key == eid)
        return True

    def stop_counts(self, changed):
        """The counts that no longer hold, and those of a changed entity's own."""
        for k in list(self.durations.armed):
            r = self.rules.get(k[0])
            if r is None or changed(k[1]) or not rules_match.while_holds(r, r["on"], k[1], self.current):
                del self.durations.armed[k]

    def changed(self, eid, state, name):
        now, had = self.clock(), self.states[eid]
        if had["data"]["state"] == state:
            return
        back = had["data"]["state"] in GONE and self.real.get(eid, state) == state
        msg = self.signal(eid, state, name, now)
        if state in GONE and had["data"]["state"] not in GONE:
            before = dict(self.durations.armed)
            self.durations.on_signal(msg, self.current, now)
            self.held[eid] = {k: v for k, v in before.items() if k not in self.durations.armed}
        else:
            for k, v in (self.held.pop(eid, {}) if back else {}).items():
                if k[0] in self.rules:
                    self.durations.armed.setdefault(k, v)       # as if it had never gone; asked again just below
            self.durations.on_signal(msg, self.current, now)
        if state not in GONE:
            self.held.pop(eid, None)
            self.real[eid] = state
        if not back:
            for r in self.index.fired(msg, self.current):
                self.fire(r, msg, now)

    # Time

    def next_in(self):
        """Seconds until something here is to be done."""
        now = self.clock()
        times = [at for _, at in self.due.values() if at] + [n for _, n, *_ in self.unsent]
        if self.lost is None:
            times += [at for at, _ in self.durations.armed.values()]
        if self.notes:
            times.append(self.save_at)
        return max(0, min([IDLE] + [t - now for t in times]))

    def wait(self, most=IDLE):
        self.news.wait(min(most, self.next_in()))

    def tick(self):
        now = self.clock()
        for key, (goes, at) in list(self.due.items()):
            if at is None or at > now:
                continue
            r = self.rules[key]
            self.due[key] = (goes, rules_time.next_time(r, now, zone(r)))
            if now - at > LATE:
                log("%s: its time passed %d s ago, let go" % (key, now - at))
                continue
            msg = {"t": "clock", "kind": "event", "src": "hub", "ts": now,
                   "data": {"at": r["at"], "late": int(now - at)}}
            if r.get("while") and self.lost is not None:
                self.failed(r, at, ["Home Assistant doesn't answer the Hub, so its condition couldn't be checked"])
            elif rules_match.while_holds(r, "clock", "", self.current):
                self.fire(r, msg, at)
        if self.lost is None:
            late = {k for k, (at, _) in self.durations.armed.items() if at < now - LATE}
            for r, msg in self.durations.tick(now):
                if (r["id"], msg.get("key", "")) in late and any(a["type"] == "tool" for a in r["do"]):
                    self.failed(r, now, ["Its time passed while Home Assistant was out of the Hub's reach, so nothing "
                                         "was switched"])
                else:
                    self.fire(r, msg, now)
        self.send_again(now)
        self.save(now)

    def turn(self):
        self.wait()
        self.take_in()
        self.tick()

    def run(self, turn=None):
        """turn (this one's own) over and over. A fault in one is logged and the rest goes on: a rule nobody foresaw
        mustn't take the reminders of the same service with it."""
        while True:
            try:
                (turn or self.turn)()
            except Exception:       # noqa: BLE001
                log(traceback.format_exc())
                time.sleep(FAULT)

    # Running one

    def fire(self, r, msg, at):
        key, now = r["id"], self.clock()
        if key in self.spent or number(r.get("expires")) and r["expires"] <= now:
            return
        if not self.rate.take(key, now):
            log("%s fired too often: dropped" % key)
            return
        if r.get("once"):
            self.spent.add(key)
        self.note(key, at)
        log("%s (%s) fired" % (key, r.get("label") or r["on"]))
        why = []
        for a in r["do"]:
            try:
                if a["type"] == "notify":
                    title, body = (fill.fill(a.get(k, ""), msg) for k in ("title", "body"))
                    self.notify(key, title.strip() or r.get("label") or r["on"], body)
                elif self.home:
                    self.home.act(a)
            except Exception as e:      # noqa: BLE001: one action's failure doesn't stop the rest, nor the other rules
                why.append(str(e) or type(e).__name__)
        if why:
            self.failed(r, at, why)

    def failed(self, r, at, why):
        """Noted for the computer's lists, and told on the phone."""
        key, text, now = r["id"], "\n".join(why)[:phones.BODY], self.clock()
        log("%s failed: %s" % (key, text.replace("\n", "; ")))
        self.note(key, at, text)
        self.told = {k: t for k, t in self.told.items() if now - t < TOLD}
        if (key, text) not in self.told:
            self.told[(key, text)] = now
            self.notify(key, "A rule failed: " + (r.get("label") or r["on"]), text)

    def notify(self, key, title, body):
        """To the phones of the rule's computer; again a while when none took it."""
        host, now = key.partition("/")[0], self.clock()
        data = phones.content({"title": title, "body": body, "app": "rules"})
        if not self.pushes.devices(host):
            log("%s: no phone gets %s's notifications" % (key, host))
        elif not self.pushes.push(data, host):
            self.unsent.append((now + LATER, now + AGAIN, host, data))

    def everyone(self, title, body):
        """What concerns every rule here, to each of their computers' phones."""
        for host in sorted({k.partition("/")[0] for k in self.rules}):
            self.notify(host + "/", title, body)

    def send_again(self, now):
        left = []
        for end, at, host, data in self.unsent:
            if at > now:
                left.append((end, at, host, data))
            elif not self.pushes.push(data, host) and now < end:
                left.append((end, now + AGAIN, host, data))
        self.unsent = left[-50:]

    def note(self, key, at, error=""):
        self.notes["ran/%s.json" % key] = {"id": key.partition("/")[2], "at": int(at), **({"error": error} if error else {})}
        self.save_at = 0
        self.save(self.clock())

    def save(self, now):
        if now < self.save_at:
            return
        for path, data in list(self.notes.items()):
            try:
                self.write(path, data)
            except (hubclient.Offline, hubclient.ServerChanged, hubclient.HubError, OSError, KeyError, ValueError) as e:
                if not self.save_at:
                    log("%s waits for the Hub: %s" % (path, e))
                self.save_at = now + SAVE_AGAIN
                return
            del self.notes[path]
        self.save_at = 0
