"""The service behind Controllers (nightdrive-controllers.service, #5755): holds each controller plugged in while its owner
doesn't need it (holder.py), does each control's action (mapping.py) and sends its signal (bus.py), and lights the pads.

One loop that sleeps until something happens: MIDI or a device coming and going (alsaseq.py), a Claude session's state, a
light's. With no controller it only waits for one. Where each controller is, for `controllers status` and the window,
is in $XDG_RUNTIME_DIR/nightdrive/controllers.json.
"""
import json
import os
import selectors
import signal
import socket
import sys
import time

import alsaseq
import bus
import holder
import layouts
import levels
import lights
import mapping
import palette
import presses
import runs
import watches

NAME = "nightdrive-controllers"     # our MIDI client's
RECHECK = (0.05, 0.3)           # s after something came: a new client gets its name a moment after it is announced
TELL = 0.1                      # s between two writes of the state while a knob turns
SCENE = (91, 108, 255)          # a scene's or a script's pad, which has no state to show


def state_path():
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive", "controllers.json") if base else None


class One:
    """A kind of controller: who has it, its actions, and what its pads show"""

    def __init__(self, seq, device, sessions_runs, watched, send=bus.send, start=presses.start, knob=levels.Knob):
        self.seq, self.device, self.runs, self.lights = seq, device, sessions_runs, watched
        self.send, self.start, self.knob = send, start, knob
        self.holder = holder.Holder(seq, device)
        self.turns = bus.Turns(send)
        self.actions, self.knobs, self.shown = {}, {}, {}
        self.wake = lambda: None        # the service's: a knob's thread has set its level
        self.places, self.touched = {}, [0, ""]     # where each knob and wheel stands, and what was used last (counted)

    @property
    def held(self):
        return self.holder.state == holder.HELD

    def set_actions(self, actions):
        """Knobs whose action changed get a new one; the others keep where they are"""
        for cid in [c for c in self.knobs if actions.get(c) != self.actions.get(c)]:
            self.knobs.pop(cid).stop()
        self.actions = actions

    def let_go(self):
        """No longer ours: the knobs may be anywhere when it comes back"""
        for k in self.knobs.values():
            k.stop()
        self.knobs, self.shown, self.places, self.touched = {}, {}, {}, [self.touched[0], ""]

    def on_midi(self, addr, message, now):
        port = self.holder.which(addr)
        got = port and self.device.read(port, message)
        if not got:
            return
        if got[0] == "layout":
            if got[1] != self.holder.layout:
                self.holder.layout, self.shown = got[1], {}
            return
        what, control, value = got
        self.touched = [self.touched[0] + 1, control["id"]]
        topic = layouts.topic(self.device, control["id"])
        data = {"device": self.device.id, "control": control["id"], "name": control["name"], "value": round(value * 100)}
        if what == "turn":
            self.places[control["id"]] = data["value"]
            self.turns.turned(topic, data, now)
            self.turn(control["id"], value)
        else:
            self.send(topic, data)
            self.press(control["id"])

    def turn(self, cid, value):
        action = self.actions.get(cid)
        if not action:
            return
        if cid not in self.knobs:
            self.knobs[cid] = self.knob(levels.level(*mapping.split(action), self.lights.level))
            self.knobs[cid].done = self.wake
        self.knobs[cid].turn(round(value * levels.FULL))

    def press(self, cid):
        kind, target = mapping.split(self.actions.get(cid, ""))
        argv = self.runs.opens(cid) if kind == "claude.run" else presses.command(kind, target) if kind else None
        if argv:
            self.start(argv)

    def look(self, cid):
        """(palette index, pulsing) of a pad"""
        kind, target = mapping.split(self.actions.get(cid, ""))
        if kind == "claude.run":
            look = self.runs.look(cid)
            return (palette.index(look[0]), look[1]) if look else (palette.OFF, False)
        if kind == "ha.toggle":
            colour = self.lights.colour(target)
            return (palette.index(colour) if colour else palette.GREY), False
        if kind == "ha.run":
            return palette.index(SCENE, dim=True), False
        return (palette.GREY if kind else palette.OFF), False

    def drawn(self):
        """What the window draws of the device as it is now: each knob's level, where the ones without an action stand, and
        the pads' lights in their own colours (the device has only its palette's)"""
        pads = {}
        for c in self.device.lit():
            kind, target = mapping.split(self.actions.get(c["id"], ""))
            look = self.runs.look(c["id"]) if kind == "claude.run" else None
            if look:
                pads[c["id"]] = {"rgb": look[0], "pulse": look[1], "name": self.runs.name(c["id"]), "state": self.runs.state(c["id"])}
            elif kind == "ha.toggle" and (rgb := self.lights.colour(target)):
                pads[c["id"]] = {"rgb": rgb}
        levels = {c: v for c, k in self.knobs.items() if (v := getattr(k, "value", None)) is not None}
        return {"levels": levels, "places": dict(self.places), "touched": list(self.touched), "pads": pads}

    def paint(self):
        """The pads as they should be, sending only what changed"""
        if not self.held:
            return
        for c in self.device.lit():
            want = self.look(c["id"])
            if self.shown.get(c["id"]) == want:
                continue
            message = self.device.light(c, self.holder.layout, *want)
            if message and self.holder.send(message):
                self.shown[c["id"]] = want


class Service:
    def __init__(self, seq, devices, sessions=None, watched=None, settings=None, **one):
        self.seq = seq
        self.sessions, self.runs = sessions or bus.Sessions(), runs.Runs()
        self.lights = watched or lights.Lights()
        self.ones = [One(seq, d, self.runs, self.lights, **one) for d in devices]
        self.settings, self.resume = settings or watches.Settings(), watches.Resume()
        self.looks, self.dirty = [0.0], True      # dirty: the settings are to be read
        # A knob's level is set by its thread, maybe after the last thing that wakes the loop: it says so here
        self.turned, self.turn = socket.socketpair()
        self.turned.setblocking(False)
        self.turn.setblocking(False)
        for o in self.ones:
            o.wake = self.wake
        self.told, self.told_at, self.untold = None, 0.0, False      # untold: something new waits for TELL to pass

    def wake(self):
        try:
            self.turn.send(b"\0")
        except OSError:         # full, so it wakes anyway; or closed
            pass

    def look(self, now):
        """Who has what, after something came or went"""
        clients, inputs = self.seq.look()
        for o in self.ones:
            if o.holder.look(clients, inputs, now):
                print(f"controllers: {o.device.name}: {o.holder.state}", file=sys.stderr, flush=True)
                if not o.held:
                    o.let_go()

    def woke(self, now):
        for o in self.ones:
            if o.holder.woke():
                o.let_go()
        self.looks = [now, *(now + s for s in RECHECK)]

    def events(self, now):
        for e in self.seq.read():
            if e[0] == "midi":
                for o in self.ones:
                    o.on_midi(e[1], e[2], now)
                continue
            if e[0] == "gone":
                for o in self.ones:
                    if o.holder.gone(e[1]):
                        o.let_go()
            self.looks = [now, *(now + s for s in RECHECK)]

    def settle(self, now):
        """Everything that follows from what has come: the holders, the settings, the pads and their sources"""
        if any(at <= now for at in self.looks):
            self.looks = [at for at in self.looks if at > now]
            self.look(now)
        elif any((w := o.holder.wait(now)) is not None and now >= o.holder.since + holder.SETTLE for o in self.ones):
            self.look(now)
        held = [o for o in self.ones if o.held]
        if held and self.dirty:
            self.dirty, values = False, mapping.ndsettings.read(mapping.AREA)
            for o in self.ones:
                o.set_actions(mapping.actions(o.device, values))
        pads = [c for o in held for c in o.device.controls if o.actions.get(c) == "claude.run"]
        if pads:
            self.sessions.open(now)
        elif self.sessions.sock:
            self.sessions.close()
            self.runs.clear()
        self.runs.place(pads)
        self.lights.follow([t for o in held for a in o.actions.values() for k, t in [mapping.split(a)] if k in ("ha.dim", "ha.toggle")])
        for o in self.ones:
            o.turns.flush(now)
            o.paint()
        self.tell(now)

    def wait(self, now):
        """Seconds the loop may sleep, None for until something comes"""
        pads = any(o.held and "claude.run" in o.actions.values() for o in self.ones)
        others = [self.lights.wait(now), self.sessions.wait(now) if pads else None]
        due = [w for w in others if w is not None]
        due += [max(0.0, self.told_at + TELL - now)] if self.untold else []
        due += [at - now for at in self.looks] + [w for o in self.ones for w in (o.holder.wait(now), o.turns.wait(now)) if w is not None]
        return max(0.0, min(due)) if due else None

    def tell(self, now):
        """state: absent, waiting (about to be taken), held (ours) or owner (its owner's); held, what the window draws
        too (One.drawn). A turning knob is told at most every TELL, its last place always"""
        state = {"devices": [{"id": o.device.id, "name": o.device.name, "state": o.holder.state, "owner": o.device.owner["name"],
                              "runs": {c: s for c, s in self.runs.pads.items()} if o.held else {},
                              **(o.drawn() if o.held else {})} for o in self.ones]}
        p = state_path()
        self.untold = False
        if state == self.told or not p:
            return
        if self.told and now - self.told_at < TELL and self.states(state) == self.states(self.told):
            self.untold = True
            return
        self.told, self.told_at = state, now
        try:
            os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
            with open(p + ".new", "w", encoding="utf-8") as f:
                json.dump(state, f)
            os.replace(p + ".new", p)
        except OSError as e:
            print(f"controllers: {p}: {e}", file=sys.stderr, flush=True)

    @staticmethod
    def states(told):
        return [d["state"] for d in told["devices"]]

    def run(self, stop):
        """Until stop (a socket) has something to read"""
        while True:
            now = time.monotonic()
            self.settle(now)
            with selectors.DefaultSelector() as sel:
                sel.register(self.seq.fileno(), selectors.EVENT_READ, "midi")
                sel.register(stop, selectors.EVENT_READ, "stop")
                sel.register(self.turned, selectors.EVENT_READ, "turned")
                if self.settings.fd >= 0:
                    sel.register(self.settings, selectors.EVENT_READ, "settings")
                if self.resume.fd is not None:
                    sel.register(self.resume.fd, selectors.EVENT_READ, "resume")
                if self.sessions.sock:
                    sel.register(self.sessions.sock, selectors.EVENT_READ, "sessions")
                if self.lights.proc:
                    sel.register(self.lights.fileno(), selectors.EVENT_READ, "lights")
                ready = {k.data for k, _ in sel.select(self.wait(time.monotonic()))}
            if "stop" in ready:
                return
            if "turned" in ready:
                self.turned.recv(4096)
            if "settings" in ready:
                self.settings.read()
                self.dirty = True
            if "resume" in ready and self.resume.read():
                self.woke(time.monotonic())
            if "midi" in ready:
                self.events(time.monotonic())
            if "sessions" in ready:
                got = self.sessions.read()
                if got is None:
                    self.runs.clear()
                else:
                    self.runs.update(got)
            if "lights" in ready:
                self.lights.read()

    def close(self):
        for o in self.ones:
            o.let_go()
            o.holder.release()
        self.lights.close()
        self.sessions.close()
        self.settings.close()
        self.resume.close()
        self.turned.close()
        self.turn.close()
        try:
            os.remove(state_path() or "")
        except OSError:
            pass


def main():
    try:
        seq = alsaseq.Seq(NAME)
    except alsaseq.Failed as e:
        # A container, or a kernel without the sequencer: nothing to hold, and no restart loop
        print(f"controllers: no MIDI here: {e}", file=sys.stderr)
        return 0
    stop, wake = socket.socketpair()
    stop.setblocking(False)
    wake.setblocking(False)
    signal.set_wakeup_fd(wake.fileno())
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, lambda *_: None)     # the loop ends by itself and gives the controller back
    service = Service(seq, layouts.load())
    try:
        service.run(stop)
    finally:
        service.close()
        seq.close()
    return 0
