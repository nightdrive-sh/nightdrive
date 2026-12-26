"""The computer at home notices the user's phone (#6003): which phone and location, and net-watch's thread that watches it.
The rules are place_near.py's, the questions place_near_net.py's.

- The choice is ~/.config/nightdrive/places-notice.json, {place, phone, router, set}: this computer's own, so not among the
  synced settings (places.json is), as another computer may be elsewhere. `places notice` sets it.
- The phone is one more teller of place_phone.py's rules, as Companion's app is, under the name near-PHONE: a reminder on
  "arrive home" hears it, and what both tell comes once. Beside place.arrive and place.leave {by: phone} it sends
  phone.home and phone.away {phone, place}, always in pairs, for a rule on the phone itself.
- It watches only while this computer is on the location's network: by its router (a cable has no SSID) or its Wi-Fi. A
  laptop gone from there (place_rules.LEAVE_HOLD) is a teller no more until it is back: what it last knew of the phone
  would else keep its own arrival from being told, and say the phone is at home for as long.
- The state's "near" (place_check.py's file) has what must hold over a restart: {phone, place, here, ip, mac}. It is
  written when it changes, not at each round.
- What the bus didn't take isn't done: the round is taken back and tried again.
"""
import json
import os
import sys
import threading
import time

import place_check
import place_near
import place_near_net as net
import place_phone
import place_rules
import places
from place_report import NoBus, pass_on

GAP = 5 * 60             # s between two rounds that says the computer slept, even if nobody told
TOUCH = 24 * 3600        # s between the words that it is still watched (place_phone.GONE forgets a silent phone)


def path():
    return os.path.expanduser("~/.config/nightdrive/places-notice.json")


def saved():
    """The choice as saved, {place, phone, router, set}, or None. set: when it was made, so one made anew is a new one."""
    try:
        with open(path()) as f:
            c = json.load(f)
    except (OSError, ValueError):
        return None
    ok = isinstance(c, dict) and all(isinstance(c.get(k), str) and c[k] for k in ("place", "phone"))
    return {"place": c["place"], "phone": c["phone"], "router": c.get("router"), "set": c.get("set")} if ok else None


def choice():
    """The choice in force, with the location's row; None without one, or when its location is gone."""
    c = saved()
    row = c and places.find(places.load(), c["place"])
    return {**c, "place": row["name"], "wifi": row["wifi"]} if row else None


def save(c):
    p = path()
    if c is None:
        if os.path.exists(p):
            os.remove(p)
        return
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with os.fdopen(os.open(p + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump({**{k: c.get(k) for k in ("place", "phone", "router")}, "set": time.time()}, f, ensure_ascii=False)
        f.write("\n")
    os.replace(p + ".tmp", p)


TELLER = "near-"


def teller(phone):
    return TELLER + phone


def by_itself(state):
    """The places a phone watches itself (Companion), not this computer for it."""
    return {n for d, p in place_phone.phones(state).items() if not d.startswith(TELLER) for n in p.get("places", {})}


def tell_no_more(c, now, send=None):
    with place_check.locked_state() as state:
        place_phone.watch(state, teller(c["phone"]), "", [], now)
        place_check.tell_phone(state, now, send or place_check.to_bus, place_check.bus_started())


def at_home(c):
    """Whether this computer is on the location's network."""
    return bool(c["router"] and c["router"] in net.routers()) or bool(set(c["wifi"]) & set(places.current_wifi()))


def keep(c, near, now, send=None):
    """near ({here, ip, mac}; None: watched no more) into the state, and the phone's list among the tellers."""
    with place_check.locked_state() as state:
        old = state.get("near") or {}
        if old and (near is None or old.get("phone") != c["phone"]):
            place_phone.watch(state, teller(old["phone"]), "", [], now)
        if near is None:
            state.pop("near", None)
        else:
            state["near"] = {"phone": c["phone"], "place": c["place"], **near}
            # A second ago: a crossing found in this same round must be newer than the list (place_phone.report)
            place_phone.watch(state, teller(c["phone"]), c["phone"], [(c["place"], near["here"] is True)], now - 1)
        place_check.tell_phone(state, now, send or place_check.to_bus, place_check.bus_started())


def choose(name, phone=None, now=None):
    """Watch phone at the location called name. → the choice, with what was found: here, True, False or None (the phone
    didn't answer; it is found once it does). One answer from elsewhere isn't sure yet (place_near.SURE), so the watcher
    starts from not knowing."""
    now = time.time() if now is None else now
    rows = places.load()
    row = places.find(rows, name)
    if row is None:
        raise places.PlaceError(places.unknown(rows, name))
    mine = net.phones()
    if not mine:
        raise places.PlaceError("No phone of yours is on Tailscale: this needs the Tailscale app on the phone and on this computer.")
    if phone is None and len(mine) > 1:
        raise places.PlaceError(f"Which phone: {', '.join(mine)}?")
    phone = mine[0] if phone is None else phone.strip().lower()
    if phone not in mine:
        raise places.PlaceError(f"{phone!r} isn't a phone of yours on Tailscale. There: {', '.join(mine)}")
    wifi, routers = places.current_wifi(), net.routers()
    if wifi and row["wifi"] and not set(wifi) & set(row["wifi"]):
        raise places.PlaceError(f"This computer isn't at {row['name']} now: it is on {', '.join(wifi)}.")
    if not wifi and not routers:
        raise places.PlaceError("This computer isn't on a network now.")
    c = {"place": row["name"], "phone": phone, "router": routers[0] if routers else None}
    where, ip, mac = net.ask(phone, 4)
    here = {"here": True, "elsewhere": False}.get(where)
    save(c)
    keep(c, {"here": here or None, "ip": ip, "mac": mac}, now)
    return {**c, "here": here}


def put(c):
    """The choice back as it was (Undo): no question of the phone, which may be away."""
    if not (isinstance(c, dict) and all(isinstance(c.get(k), str) for k in ("place", "phone"))):
        raise places.PlaceError("notice put takes the choice as JSON, or null.")
    save(c)
    keep(c, {"here": None, "ip": None, "mac": None}, time.time())


def now_is():
    """For `places list`: {place, phone, here} of the choice in force, or None."""
    c = choice()
    near = place_check.read_state().get("near") or {}
    return c and {"place": c["place"], "phone": c["phone"],
                  "here": near.get("here") if near.get("phone") == c["phone"] else None}


def off():
    c = saved()
    save(None)
    keep(c, None, time.time())
    return c


class Watcher:
    """One phone's rounds. send, home, ping and ask are the tests' to replace."""

    def __init__(self, send=None, home=at_home, ping=net.ping, ask=net.ask):
        self.send, self.home, self._ping, self._ask = send or place_check.to_bus, home, ping, ask
        self.n = self.c = None
        self.ip = self.mac = None
        self.last = self.touched = 0
        self.kept = self.broken = self.gone = None

    def ping(self):
        return self._ping(self.ip, self.mac)

    def ask(self):
        where, ip, mac = self._ask(self.c["phone"])
        if ip:
            self.ip, self.mac = ip, mac
        return where

    def near(self):
        return {"here": self.n["here"], "ip": self.ip, "mac": self.mac}

    def start(self, c, now):
        """The choice is new, or was made again: from what the state has of it."""
        got = place_check.read_state().get("near") or {}
        got = got if (got.get("phone"), got.get("place")) == (c["phone"], c["place"]) else {}
        self.c, self.ip, self.mac = c, got.get("ip"), got.get("mac")
        self.n = place_near.fresh(now, got.get("here"))
        self.kept, self.touched = None, 0

    def round(self, now, asleep=False):
        c = choice()
        if c is None or asleep or not self.home(c):
            self.broken = True
            if c is None:
                self.n = self.c = self.gone = None
            elif not asleep:
                self.gone = self.gone or now
                if self.kept and now - self.gone >= place_rules.LEAVE_HOLD:
                    tell_no_more(c, now, self.send)
                    self.kept = None            # told of again once back
            return None
        self.gone = None
        if self.n is None or c != self.c:
            self.start(c, now)
        elif self.broken or not 0 <= now - self.last < GAP:
            place_near.resume(self.n, now)
        self.broken, self.last = False, now
        before = dict(self.n)
        event = place_near.step(self.n, now, self.ping, self.ask)
        try:
            if choice() != c:                  # changed while the phone was asked: the next round's
                return None
            if event:
                self.tell(*event, now)
            if self.near() != self.kept or now - self.touched > TOUCH:
                keep(c, self.near(), now, self.send)
                self.kept, self.touched = self.near(), now
        except NoBus:
            self.n = before
            return None
        return event

    def tell(self, what, made, now):
        name, phone = self.c["place"], self.c["phone"]
        topic = "phone.home" if what == "arrive" else "phone.away"
        with place_check.locked_state() as state:
            told, crossing = place_phone.report_whole(state, teller(phone), name, what, made, now)
            sent = self.send(topic, {"phone": phone, "place": name}, "event", made)
            if sent is not False and told:
                sent = self.send("place." + what, {"place": name, "by": "phone"}, "event", made)
            if sent is False:
                raise NoBus("the signal bus isn't up: not told yet")      # nothing of it is kept: locked_state
        if crossing:
            pass_on(name, crossing)
        place_check.log(f"{what} {name} (phone on the network{'' if told else ', told already'})")


class Thread(threading.Thread):
    """net-watch's: a round a minute. A thread, as a round waits for the phone up to half a minute."""

    def __init__(self, watcher=None, every=place_near.ROUND):
        super().__init__(daemon=True, name="place-near")
        self.watcher, self.every, self.sleeping = watcher or Watcher(), every, False

    def asleep(self, value):
        self.sleeping = value

    def run(self):
        while True:
            try:
                self.watcher.round(time.time(), self.sleeping)
            except Exception as e:             # one bad round mustn't end the watching
                print("place-near:", e, file=sys.stderr)
            time.sleep(self.every)


def started():
    t = Thread()
    t.start()
    return t
