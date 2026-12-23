"""The service behind Controllers (nightdrive-controllers.service, #5755): holds each controller plugged in while its owner
doesn't need it, does each control's action (mapping.py) and sends its signal (bus.py). one.py is a MIDI controller, which
Studio may need, and pad.py a game controller, a game's as one runs.

One loop that sleeps until something happens: MIDI or a device coming and going (alsaseq.py, watches.Inputs), a button, a
Claude session's state, a light's. With no controller it only waits for one. Where each controller is, for `controllers status` and the window,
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
import layouts
import lights
import mapping
import one
import pad
import presses
import runs
import watches
import wl

NAME = "nightdrive-controllers"     # our MIDI client's
RECHECK = (0.05, 0.3)           # s after something came: a new client gets its name a moment after it is announced
TELL = 0.1                      # s between two writes of the state while a knob turns


def state_path():
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive", "controllers.json") if base else None


class Service:
    def __init__(self, seq, devices, sessions=None, watched=None, settings=None, desk=None, send=bus.send, start=presses.start,
                 midi=None, pads=None):
        """seq: None on a computer without MIDI. midi, pads: the tests' own parts of a One and a Pad"""
        self.seq, self.desk = seq, desk or wl.Desk()
        self.sessions, self.runs = sessions or bus.Sessions(), runs.Runs()
        self.lights = watched or lights.Lights()
        self.ones = [one.One(seq, d, self.runs, self.lights, self.desk, send=send, start=start, **(midi or {})) for d in devices if d.midi and seq]
        self.pads = [pad.Pad(d, self.desk, send, start, **(pads or {})) for d in devices if d.pad and (pads or pad.gamepad.evdev)]
        self.all = self.ones + self.pads
        read = [o.device for o in self.all]
        self.unread = [d for d in devices if d not in read]     # no MIDI here, or no python3-evdev: said, not "not connected"
        for d in self.unread:
            print(f"controllers: {d.name} can't be read here: {'no MIDI' if d.midi else 'python3-evdev is missing'}", file=sys.stderr, flush=True)
        self.inputs = watches.Inputs() if self.pads else None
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
        midi = self.seq.look() if self.ones else ()
        for o in self.all:
            if o.look(now, *midi) if o in self.ones else o.look(now):
                print(f"controllers: {o.device.name}: {o.state}", file=sys.stderr, flush=True)

    def woke(self, now):
        for o in self.all:
            o.woke()
        self.again(now)

    def again(self, now):
        """Something came or went: looked at now, and once more when it is ready"""
        self.looks = [now, *(now + s for s in RECHECK)]

    def events(self, now):
        for e in self.seq.read() if self.seq else ():
            if e[0] == "midi":
                for o in self.ones:
                    o.on_midi(e[1], e[2], now)
                continue
            if e[0] == "gone":
                for o in self.ones:
                    o.gone(e[1])
            self.again(now)

    def settle(self, now):
        """Everything that follows from what has come: the holders, the settings, the pads and their sources"""
        if any(at <= now for at in self.looks):
            self.looks = [at for at in self.looks if at > now]
            self.look(now)
        elif any(o.due(now) for o in self.all):
            self.look(now)
        held = [o for o in self.all if o.held]
        if held and self.dirty:
            self.dirty, values = False, mapping.ndsettings.read(mapping.AREA)
            for o in self.all:
                o.set_actions(mapping.actions(o.device, values))
        pads = [c for o in held for c in o.device.controls if o.actions.get(c) == "claude.run"]
        if pads:
            self.sessions.open(now)
        elif self.sessions.sock:
            self.sessions.close()
            self.runs.clear()
        self.runs.place(pads)
        self.lights.follow([t for o in held for a in o.actions.values() for k, t in [mapping.split(a)] if k in ("ha.dim", "ha.toggle")])
        for o in self.all:
            o.tick(now)
        if any(o.due(now) for o in self.pads):      # a game seen just now has its controller at once
            self.look(now)
        if self.desk.wait(now) == 0:
            self.desk.close()
        self.tell(now)

    def wait(self, now):
        """Seconds the loop may sleep, None for until something comes"""
        pads = any(o.held and "claude.run" in o.actions.values() for o in self.ones)
        others = [self.lights.wait(now), self.sessions.wait(now) if pads else None]
        due = [w for w in (*others, self.desk.wait(now)) if w is not None]
        due += [max(0.0, self.told_at + TELL - now)] if self.untold else []
        due += [at - now for at in self.looks] + [w for o in self.all if (w := o.wait(now)) is not None]
        return max(0.0, min(due)) if due else None

    def tell(self, now):
        """state: unread (this computer lacks what it takes), absent, waiting (about to be taken), held (ours) or owner (its owner's); held, what the window draws
        too (One.drawn). A turning knob is told at most every TELL, its last place always"""
        state = {"devices": [{"id": o.device.id, "name": o.device.name, "state": o.state, "owner": o.device.owner["name"],
                              "runs": dict(self.runs.pads) if o.held and o in self.ones else {},
                              **(o.drawn() if o.held else {})} for o in self.all]
                 + [{"id": d.id, "name": d.name, "state": "unread", "owner": d.owner["name"], "runs": {}} for d in self.unread]}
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
                if self.seq:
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
                if self.inputs and self.inputs.fd >= 0:
                    sel.register(self.inputs, selectors.EVENT_READ, "inputs")
                if self.desk.sock:
                    sel.register(self.desk.sock, selectors.EVENT_READ, "desk")
                for p in self.pads:
                    for file, read in p.files():
                        sel.register(file, selectors.EVENT_READ, read)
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
            if "desk" in ready and self.desk.sock:      # first: a lock that came counts before the button after it
                self.desk.read()
            if "inputs" in ready:
                self.inputs.read()
                self.again(time.monotonic())
            for read in ready:
                if callable(read):
                    read(time.monotonic())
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
        for o in self.all:
            o.close()
        self.desk.close()
        if self.inputs:
            self.inputs.close()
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
        # A container, or a kernel without the sequencer: a game controller may be there all the same
        print(f"controllers: no MIDI here: {e}", file=sys.stderr)
        seq = None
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
        if seq:
            seq.close()
    return 0
