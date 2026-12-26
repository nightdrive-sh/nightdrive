"""A game controller on the desktop (#5757): ours while no game runs (games.py), and then nobody else sees it, so Steam in the
background doesn't move its pointer or open its own things by it. As a game starts it is let go whole: not grabbed, not
even opened, so the game has it as if we weren't here. It has the calls of one.py's One, for the service's loop."""
import gamepad
import games
import layouts
import presses
from holder import ABSENT, HELD, OWNER, WAITING
from xbox_button import HOLD  # hypr/scripts, whose path games.py adds: the same button where this isn't installed

SETTLE = 0.5            # s from a controller coming, or a game ending, to taking it, and between tries when it can't be had
DELAY, EVERY = 0.40, 0.12       # s a direction or the volume is held before it repeats, and between the repeats
REPEATS = ("volume.up", "volume.down")
FRAME = 1 / 60          # s between a stick's scrolls
SPEED = 2200            # px/s with the stick at its end; less by the square nearer the middle, for a slow read
GAMES_OWN = ("lb", "rb", "x", "y")      # what Games' window has a use for: its views, a game's page, and Game Mode
ONCE = 0.35             # s: one press of the Xbox button may come as two keys, one after the other


class Pad:
    def __init__(self, device, desk, send, start, find=gamepad.find, reader=gamepad.Reader, watched=None):
        self.device, self.desk, self.send, self.start = device, desk, send, start
        self.find, self.reader, self.games = find, reader, watched or games.Games()
        self.state, self.since = ABSENT, 0.0
        self.there, self.readers = [], {}       # the device files of its kind, and the ones open
        self.actions, self.touched, self.pressed = {}, [0, ""], {}
        self.in_games = False                   # Games was opened from here, and may still be in front
        self.holds = {}                         # a button that does another thing held (`held`) -> [when it is, its value]
        self.repeats = {}                       # a control -> [when it is due, what it does again]
        self.ways, self.scrolls, self.scrolled = {}, {}, 0.0    # a stick -> its direction; -> its speed

    @property
    def held(self):
        return self.state == HELD

    def set_actions(self, actions):
        if actions != self.actions:
            self.actions = actions
            self.rest()

    def rest(self):
        """Nothing is held any more"""
        self.holds = {}
        self.repeats, self.ways = {}, {}
        if self.scrolls:
            self.scrolls = {}
            self.desk.scroll(0, 0)

    def let_go(self):
        for r in self.readers.values():
            r.close()
        self.in_games = False
        self.readers, self.touched = {}, [self.touched[0], ""]
        self.rest()

    def look(self, now):
        """What there is and whose it is -> the state. True when it changed"""
        was = self.state
        self.there = self.find(self.device.pad["match"])
        for p in [p for p in self.readers if p not in self.there]:
            self.readers.pop(p).close()
            self.rest()
        if not self.there:
            self.games.close()
            self.state = ABSENT
            return self.state != was
        self.games.open(now)
        if self.games.name:
            self.let_go()
            self.state = OWNER
            return self.state != was
        if was in (ABSENT, OWNER):
            self.state, self.since = WAITING, now
        elif self.missing() and now >= self.since + SETTLE:
            self.since = now
            for p in self.missing():
                try:
                    self.readers[p] = self.reader(p, list(self.device.controls.values()))
                except OSError:         # not ready, another program's (Games opened over a game), or a button is down
                    pass
        if self.state == HELD or self.readers:
            self.state = HELD if self.readers else WAITING
        return self.state != was

    def missing(self):
        return [p for p in self.there if p not in self.readers]

    def due(self, now):
        """Whether a look is due by itself"""
        if not self.there:
            return False
        if self.games.name or self.state == OWNER:
            return bool(self.games.name) != (self.state == OWNER)
        return bool(self.missing()) and now >= self.since + SETTLE

    def wait(self, now):
        """Seconds until something is due, None for never"""
        due = [self.games.wait(now)]
        if self.there and self.state != OWNER and self.missing():
            due.append(max(0.05, self.since + SETTLE - now))
        due += [max(0.0, at - now) for at, _ in [*self.repeats.values(), *self.holds.values()]]
        if self.scrolls:
            due.append(max(0.0, self.scrolled + FRAME - now))
        return min((d for d in due if d is not None), default=None)

    def files(self):
        """What wakes the loop, and what then to call"""
        out = [(r, lambda now, p=p: self.read(p, now)) for p, r in self.readers.items()]
        return out + ([(self.games.sock, self.games.read)] if self.games.sock else [])

    def read(self, path, now):
        r = self.readers.get(path)
        try:
            events = r.read() if r else []
        except OSError:         # off, or out of reach: /dev/input says so too, a moment after
            self.readers.pop(path).close()
            self.rest()
            self.since = now
            self.state = HELD if self.readers else WAITING
            return
        for e in events:
            if e[0] == "press":
                self.down(e[1], e[2], now)
            elif e[0] == "release":
                self.repeats.pop(e[1]["id"], None)
                held = self.holds.pop(e[1]["id"], None)
                if held:                # let go before it was a hold
                    self.press(e[1], held[1], now)
            else:
                self.move(e[1], e[2], e[3], now)

    def tell(self, c, now, **more):
        self.touched = [self.touched[0] + 1, c["id"]]
        self.send(layouts.topic(self.device, c["id"]), {"device": self.device.id, "control": c["id"], "name": c["name"], **more})

    def down(self, c, value, now):
        cid = c["id"]
        if "keys" in c and len(c["keys"]) > 1:
            last, self.pressed[cid] = self.pressed.get(cid, -ONCE), now
            if now - last < ONCE:
                return
        if "held" in c:
            self.holds[cid] = [now + HOLD, value]
        else:
            self.press(c, value, now)

    def press(self, c, value, now):
        cid = c["id"]
        self.desk.stir()
        self.tell(c, now, value=round(value * 100))
        action = self.actions.get(cid, "")
        presses.press(action, self.desk, self.start, games=cid if self.in_games and cid in GAMES_OWN else "")
        # Not over at Back, which may only leave a game's page: whether Games is still in front is asked at each press
        if action in ("desktop.games", "desktop.launcher", "desktop.bigpicture"):
            self.in_games = action == "desktop.games"
        if action in REPEATS:
            self.repeats[cid] = [now + DELAY, lambda: self.act(action)]

    def act(self, action):
        presses.press(action, self.desk, self.start)

    def move(self, c, x, y, now):
        cid, was = c["id"], self.ways.get(c["id"], "")
        way, action = gamepad.direction(x, y, was), self.actions.get(cid, "")
        if way != was:
            self.ways[cid] = way
            self.repeats.pop(cid, None)
            if way:
                self.desk.stir()
                self.tell(c, now, direction=way)
                if action == "key.move":
                    self.desk.key(way)
                    self.repeats[cid] = [now + DELAY, lambda: self.desk.key(self.ways[cid])]
        if action != "key.scroll":
            return
        if x or y:
            if not self.scrolls:
                self.scrolled = now
                self.start(presses.lua("aim()"))
            self.scrolls[cid] = (x * abs(x) * SPEED, y * abs(y) * SPEED)
        elif self.scrolls.pop(cid, None) and not self.scrolls:
            self.desk.scroll(0, 0)

    def tick(self, now):
        self.games.tick(now)
        for cid, (at, value) in list(self.holds.items()):
            if now >= at:
                del self.holds[cid]
                self.press(self.device.controls[self.device.controls[cid]["held"]], value, now)
        for r in list(self.repeats.values()):
            if now >= r[0]:
                r[0] = now + EVERY
                r[1]()
        if self.scrolls and now >= self.scrolled + FRAME:
            # By the time that went, not by the frame: a loop held up for a moment scrolls no less, up to a tenth
            went, self.scrolled = min(0.1, now - self.scrolled), now
            self.desk.scroll(*(sum(v[i] for v in self.scrolls.values()) * went for i in (0, 1)))

    def drawn(self):
        return {"levels": {}, "places": {}, "touched": list(self.touched), "pads": {}}

    def woke(self):
        """After a sleep: a wireless one has gone and says so itself"""
        return False

    def close(self):
        self.let_go()
        self.games.close()
        self.state = ABSENT

