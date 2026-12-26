"""The rules that run on the Hub's machine (#5735; the computer's side: config/signals/rules_hub.py), which their
computers never run themselves. Two services have one of these: server.py runs the rules of a time and a notification,
home.py those that need Home Assistant, so its token stays out of the first.

It is the bus's engine (rules_engine.py) cut to what such a rule may be, on the same matching and counting
(rules_match.py, rules_time.py):
- A clock rule goes by its own zone. One whose time passed while this was starting still runs when it is under LATE s
  late, else it is let go: nothing here turns a device on hours late.
- A state's first value is how things stand, not a change. One that goes unavailable and comes back as it was (Home
  Assistant started again) hasn't changed either, but going unavailable is a change a rule may wait for.
- Home Assistant out of reach: its changes are missed, and a condition can't be asked (a time waits for it LATE s).
  A change found within LATE s of the loss counts, an older one is how things stand: each entity by itself, as a Home
  Assistant that starts gives some late, or as unavailable first (doubt). A `for` whose time passed meanwhile still
  tells the phone, but switches nothing. An entity that was away by itself, with Home Assistant there, and comes back
  as something else has changed, however long it was: so Home Assistant's own automations take it.
- A `for` that has fired doesn't again until its conditions break, also when this and Home Assistant both start again:
  the note on the Hub has the entities it still holds for (holds).
- A rule on a location goes by the phone's crossings in the collection (crossings.py, #5736): each once, whoever tells it.
  One the phone could tell only later still notifies within LATER, but switches nothing past crossings.LATE.
- Each action looks at the clock again: the one before it may have waited for Home Assistant half a minute.
- Each run is noted on the Hub, ran/HOST/ID.json, for the computer's lists, for a once rule's leaving, and so that a
  restart doesn't run it again. The Hub out of reach doesn't stop a rule: the note goes when it can.
- What fails is told on the phones of the rule's computer, once: the same failure of a rule again only a day later.
  A notification that reached no phone is tried again for LATER s, as it does no harm late.
"""
import datetime
import re
import threading
import time
import traceback
import zoneinfo

import client as hubclient
import crossings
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
MOST = 500                # rules of one computer: as many as it keeps itself (rules_store.MAX_RULES)
FILE = re.compile(r"(rules|ran)/([A-Za-z0-9_-]{1,64})/([A-Za-z0-9_-]{1,64})\.json")
GONE = ("unavailable", "unknown")
TOO_LATE = "Its time passed while the Hub was held up or didn't reach Home Assistant, so nothing was switched"
PLACE_LATE = "Your phone told of it too late, so nothing was switched"
UNASKED = "%s in Home Assistant, so its condition couldn't be checked"
NO_HOME = "Home Assistant doesn't answer the Hub, so its condition couldn't be checked"
DONE = float("inf")       # a count's time once it has fired (rules_time.Durations)
NO_PHONE = "No phone gets this computer's notifications (Companion › Notifications)"
NOT_SENT = "The notification didn't reach the phone in an hour"


def number(v):
    return v if due.number(v) else 0


def zone(rule):
    """The zone the rule was made in, or this machine's when it can't be told (None)."""
    try:
        return zoneinfo.ZoneInfo(rule["zone"]) if rule.get("zone") else None
    except (ValueError, OSError, zoneinfo.ZoneInfoNotFoundError):
        return None


def holds(note):
    """The entities a rule's note says its count has fired for and still holds."""
    v = note.get("holds") if isinstance(note, dict) else None
    return sorted(e for e in v if isinstance(e, str)) if isinstance(v, list) else []


def whiles(rule):
    """The entities of its while conditions."""
    return [c["key"].lower() for c in rule.get("while", ()) if c.get("key")]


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
        self.places = crossings.Rules()      # the rules on a location
        self.first = True
        self.said = {}           # a file left out → why, for the log once
        self.spent, self.rate = set(), rules_rate.Rate()
        self.states, self.real, self.held = {}, {}, {}      # entity → its signal; its last real state; counts it stopped
        self.lost = clock()      # since when Home Assistant's states aren't known, None while they are
        self.doubt = {}          # entity → since when its real state isn't known: a loss, until it says one again
        self.ran = {}            # rule → its note, as it is on the Hub or on its way there
        self.farewell, self.asleep = None, {}    # stop(): what to tell the phones; the times that were due then
        self.notes, self.save_at = {}, 0
        self.unsent, self.told = [], {}

    # What the other thread gives

    def give(self, files):
        """The collection's files now, {} for a service that isn't the one to run them."""
        with self.lock:
            self.inbox = dict(files)
        self.news.set()

    def stop(self, why):
        """No rules until files are given again, and the phones told why."""
        with self.lock:
            self.inbox, self.farewell = {}, why
        self.news.set()

    def take_in(self):
        with self.lock:
            files, self.inbox = self.inbox, None
            why, self.farewell = self.farewell, None
            self.news.clear()
        if why and self.rules:
            self.asleep = dict(self.due)
            self.everyone("The Hub's rules stopped", why)
        if files is not None:
            self.load(files)

    def load(self, files):
        self.files, now = files, self.clock()
        rules, ran, count = {}, {}, {}
        # A run the Hub hasn't been told of yet counts too: a once rule mustn't come back with the Hub
        for path, d in sorted({**files, **self.notes}.items()):
            m = FILE.fullmatch(path)
            if not m:
                continue
            key = m.group(2) + "/" + m.group(3)
            if m.group(1) == "ran":
                if isinstance(d, dict):
                    ran[key] = number(d.get("at"))
                    self.ran.setdefault(key, d)
                continue
            why = check.whole(d)
            if not why and (d.get("hub") is not True or d.get("id") != m.group(3)):
                why = ["not a rule for the Hub"]
            if why:
                if self.said.get(path) != why:
                    log("%s left out: %s" % (path, "; ".join(why)[:300]))
                self.said[path] = why
            elif check.needs_home(d) == (self.home is not None):
                count[m.group(2)] = count.get(m.group(2), 0) + 1
                if count[m.group(2)] <= MOST:
                    rules[key] = dict(d, id=key)
                elif self.said.get(path) != MOST:
                    self.said[path] = MOST
                    log("%s left out: more than %d rules of one computer" % (path, MOST))
        self.spent = {k for k in self.spent if k in rules} | {k for k, r in rules.items() if r.get("once") and ran.get(k)}
        self.rules = {k: r for k, r in rules.items() if k not in self.spent}
        live = list(self.rules.values())
        self.index = rules_match.Index(live)
        self.durations.load(live)
        clocks, before = {}, {**self.asleep, **self.due}
        for key, r in self.rules.items():
            if r["on"] != "clock":
                continue
            goes = (r["at"], tuple(r.get("days", ())), r.get("zone"))
            if key in before and before[key][0] == goes and (before[key][1] or 0) > ran.get(key, 0):
                clocks[key] = before[key]       # also one that passed while the rules were stopped: it is told
                continue
            after = max(now - LATE, min(now, number(r.get("created"))), ran.get(key, 0)) if self.first else now
            clocks[key] = (goes, rules_time.next_time(r, after, zone(r)))
        self.due = clocks
        self.places.load(files, self.rules, ran, now, self.first)
        wanted = set(self.entities())
        for d in (self.states, self.doubt, self.real, self.held):
            for e in [e for e in d if e not in wanted]:
                del d[e]
        if files:
            self.first, self.asleep = False, {}

    def entities(self):
        return sorted({e for r in self.rules.values() for e in check.entities(r)})

    # Home Assistant's states

    def current(self, topic, key=""):
        return self.states.get(key.lower()) if topic == check.TOPIC else None

    def lose(self, ago=0):
        """Home Assistant went out of reach, `ago` s before it was noticed."""
        if self.lost is None:
            self.lost = self.clock() - ago
            for eid in self.states:
                self.doubt.setdefault(eid, self.lost)

    def came(self, rows):
        """What Home Assistant told (ha.poll's rows; after a loss every entity it has): for an entity in doubt for long,
        how things stand; else changes."""
        now = self.clock()
        new = False
        if self.lost is not None:       # one it doesn't have yet, or any more, isn't as it was before the loss
            has = {row[0] for row in rows}
            rows = list(rows) + [(eid, "unavailable", None, None) for eid in self.states if eid not in has]
        for eid, state, name, since in rows:
            if eid not in self.states or now - self.doubt.get(eid, now) > LATE:
                new = self.stands(eid, state, name, number(since)) or new
            else:
                self.changed(eid, state, name, number(since))
            if state not in GONE:
                self.doubt.pop(eid, None)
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

    def stands(self, eid, state, name, since):
        """since: when Home Assistant says it became so, or 0 → whether it is news: not what was known."""
        had, now = self.states.get(eid), self.clock()
        if had and had["data"]["state"] == state and state in GONE:
            return False
        if not had:         # the counts that had fired when this one started, if they still hold
            for key, note in self.ran.items():
                if key in self.rules and eid in holds(note):
                    self.held.setdefault(eid, {}).setdefault((key, eid), (DONE, {}))
        moved = since > self.doubt.get(eid, since)      # it changed after it was last known, whatever it is now
        if had and had["data"]["state"] == state:
            if moved:
                self.signal(eid, state, name, since)
                self.unfinished(eid)
            return moved
        self.signal(eid, state, name, since or now)
        if state in GONE:
            self.hold(eid)
            return True
        self.release(eid)
        if moved or self.real.get(eid) != state:
            self.unfinished(eid)
        self.real[eid] = state
        return True

    def broken(self, k):
        """Whether what a count (rule, entity) counts no longer holds."""
        r, msg = self.rules.get(k[0]), self.states.get(k[1])
        return r is None or msg is None or not rules_match.matches(r, msg, self.current)

    def unfinished(self, eid):
        """The counts still going that need this entity start again from its new time. A finished one stays: Home
        Assistant's own start gives every entity a new time, and a light mustn't come on again for that."""
        for k, (at, _) in list(self.durations.armed.items()):
            if at != DONE and eid in self.asked(k):
                del self.durations.armed[k]

    def asked(self, k):
        """The entities a count (rule, entity) goes by: its own and the while's."""
        return [k[1]] + whiles(self.rules.get(k[0], {}))

    def away(self, eids):
        """The first of these whose real state isn't known, or None."""
        return next((e for e in eids if e not in self.states or self.states[e]["data"]["state"] in GONE), None)

    def hold(self, eid):
        """The entity went unavailable: the counts that end by it are kept aside, for its coming back as it was."""
        for k, v in list(self.durations.armed.items()):
            if self.broken(k):
                self.held.setdefault(eid, {})[k] = v
                del self.durations.armed[k]

    def release(self, eid):
        """It has a real state again. Its counts go on as if it had never been away where the rule still matches (as it
        was, or a sensor still over the limit), unless another entity of the rule is away: then they wait for that one."""
        for k, v in self.held.pop(eid, {}).items():
            if k[0] not in self.rules:
                continue
            away = self.away(self.asked(k))
            if away:
                self.held.setdefault(away, {}).setdefault(k, v)
            else:
                self.durations.armed.setdefault(k, v)
        for kept in self.held.values():         # those that wait for another entity are over if this one ends them
            for k in [k for k in kept if k[1] == eid]:
                r = self.rules.get(k[0])
                if r is None or not rules_match.matches(dict(r, **{"while": []}), self.states[eid], self.current):
                    del kept[k]
        for k in [k for k in self.durations.armed if self.broken(k)]:
            del self.durations.armed[k]

    def changed(self, eid, state, name, since):
        now, had = self.clock(), self.states[eid]
        was = had["data"]["state"]
        if was == state:
            return
        back = was in GONE and self.real.get(eid, state) == state
        msg = self.signal(eid, state, name, now)
        if state in GONE:
            self.hold(eid)
        else:
            self.release(eid)
        self.durations.on_signal(msg, self.current, now)
        if state not in GONE:
            self.real[eid] = state
        if not back:
            for r in self.index.fired(msg, self.current):
                self.fire(r, msg, min(now, since or now))

    # Time

    def blocked(self, r):
        """Why a time's condition can't be asked now, or "": Home Assistant isn't there or hasn't told its states yet,
        or an entity of it is away (one waited for as unavailable is as it should be)."""
        if not r.get("while"):
            return ""
        if self.lost is not None:
            return NO_HOME
        if rules_match.while_holds(r, "clock", "", self.current):
            return ""
        away = self.away(whiles(r))
        if away is None:
            return ""
        return UNASKED % (away + (" isn't there" if away not in self.states else " is unavailable"))

    def crossed(self):
        """The rules on a location whose phone came or went."""
        for key, c in self.places.waiting():
            now, r, at = self.clock(), self.rules.get(key), c["made"]
            if r is None or key in self.spent or self.places.again(key, c):
                continue
            why = self.blocked(r)
            if why and now - at < LATE:
                continue
            self.places.had(key, c)
            if now - at > crossings.LATER:
                log("%s: the phone told of it %d s late: let go" % (key, now - at))
                continue
            msg = {"t": r["on"], "kind": "event", "src": "hub", "ts": at, "data": {"place": c["place"], "by": "phone"}}
            if why:
                if r.get("once"):
                    self.spent.add(key)
                self.failed(r, at, [why])
            elif rules_match.matches(r, msg, self.current):
                self.fire(r, msg, at, crossings.LATE, PLACE_LATE)

    def next_in(self):
        """Seconds until something here is to be done."""
        now = self.clock()
        times = [at + LATE if at <= now and self.blocked(self.rules[k]) else at for k, (_, at) in self.due.items() if at] + [n for _, n, *_ in self.unsent]
        times += [c["made"] + LATE for k, c in self.places.waiting() if k in self.rules and k not in self.spent]
        if self.lost is None:
            times += [at for at, _ in self.durations.armed.values()]
        if self.notes:
            times.append(self.save_at)
        return max(0, min([IDLE] + [t - now for t in times]))

    def wait(self, most=IDLE):
        self.news.wait(min(most, self.next_in()))

    def tick(self):
        for key, (goes, at) in list(self.due.items()):
            now = self.clock()
            r = self.rules[key]
            why = self.blocked(r) if at and at <= now else ""
            if at is None or at > now or why and now - at < LATE:
                continue
            self.due[key] = (goes, rules_time.next_time(r, now, zone(r)))
            day = rules_time.DAYS[datetime.datetime.fromtimestamp(at, zone(r)).weekday()]
            msg = {"t": "clock", "kind": "event", "src": "hub", "ts": now,
                   "data": {"at": r["at"], "day": day, "late": int(now - at)}}
            if why or now - at > LATER:
                if r.get("once"):
                    self.spent.add(key)
                self.failed(r, at, [why or TOO_LATE])
            elif rules_match.while_holds(r, "clock", "", self.current):
                self.fire(r, msg, at)
        self.crossed()
        now = self.clock()
        if self.lost is None:
            due_at = {k: at for k, (at, _) in self.durations.armed.items()}
            for r, msg in self.durations.tick(now):
                self.fire(r, msg, due_at[(r["id"], msg.get("key", ""))])
            self.remember()
        self.send_again()
        self.save()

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

    def fire(self, r, msg, at, late=LATE, too_late=TOO_LATE):
        """late: how long after `at` a device is still switched; too_late: what is told when it isn't."""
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
                    if not self.notify(key, title.strip() or r.get("label") or r["on"], body, at):
                        why.append(NO_PHONE)
                elif self.clock() - at > late:
                    if too_late not in why:
                        why.append(too_late)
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

    def notify(self, key, title, body, at=None):
        """To the phones of the rule's computer; again a while when none took it. at: the run's, noted as failed when it
        never went → whether there is a phone."""
        host, now = key.partition("/")[0], self.clock()
        data = phones.content({"title": title, "body": body, "app": "rules"})
        if not self.pushes.devices(host):
            log("%s: no phone gets %s's notifications" % (key, host))
            return False
        if not self.pushes.push(data, host):
            self.unsent = self.unsent[-49:] + [(now + LATER, now + AGAIN, host, data, key, at)]
        return True

    def everyone(self, title, body):
        """What concerns every rule here, to each of their computers' phones."""
        for host in sorted({k.partition("/")[0] for k in self.rules}):
            self.notify(host + "/", title, body)

    def send_again(self):
        """Those whose time it is, until one doesn't go: with the relay away each takes seconds, and a rule's time may
        be now."""
        for one in list(self.unsent):
            end, again, host, data, key, at = one
            now = self.clock()
            if again > now:
                continue
            self.unsent.remove(one)
            if self.pushes.push(data, host):
                continue
            if now < end:
                self.unsent.append((end, self.clock() + AGAIN, host, data, key, at))
            elif at is not None and self.ran[key].get("at") == int(at):
                self.note(key, at, NOT_SENT)
            return

    def note(self, key, at, error=""):
        held = holds(self.ran.get(key))
        self.put(key, {"id": key.partition("/")[2], "at": int(at), **({"error": error} if error else {}),
                       **({"holds": held} if held else {})})

    def put(self, key, note):
        self.ran[key] = self.notes["ran/%s.json" % key] = note
        self.save()

    def remember(self):
        """Which counts have fired and still hold, noted as that changes."""
        now = {}
        for k, (at, _) in [*self.durations.armed.items(), *(kv for kept in self.held.values() for kv in kept.items())]:
            if at == DONE:
                now.setdefault(k[0], set()).add(k[1])
        for key, r in self.rules.items():
            if "for" not in r:
                continue
            before = holds(self.ran.get(key))
            held = sorted(now.get(key, set()) | {e for e in before if e not in self.states})     # not heard of yet
            if held != before:
                note = {k: v for k, v in self.ran.get(key, {"id": key.partition("/")[2]}).items() if k != "holds"}
                self.put(key, {**note, **({"holds": held} if held else {})})

    def save(self):
        if self.clock() < self.save_at:
            return
        for path, data in list(self.notes.items()):
            try:
                self.write(path, data)
            except (hubclient.Offline, hubclient.ServerChanged, hubclient.HubError, OSError, KeyError, ValueError) as e:
                if not self.save_at:
                    log("%s waits for the Hub: %s" % (path, e))
                self.save_at = self.clock() + SAVE_AGAIN
                return
            del self.notes[path]
        self.save_at = 0
