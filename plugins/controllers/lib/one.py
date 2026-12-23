"""A MIDI controller on the desktop: who has it (holder.py), its knobs' levels, its presses, and what its pads show."""
import bus
import holder
import layouts
import levels
import mapping
import palette
import presses

SCENE = (91, 108, 255)          # a scene's or a script's pad, which has no state to show


class One:
    """A kind of controller: who has it, its actions, and what its pads show"""

    def __init__(self, seq, device, sessions_runs, watched, desk, send=bus.send, start=presses.start, knob=levels.Knob):
        self.seq, self.device, self.runs, self.lights = seq, device, sessions_runs, watched
        self.desk, self.send, self.start, self.knob = desk, send, start, knob
        self.holder = holder.Holder(seq, device)
        self.turns = bus.Turns(send)
        self.actions, self.knobs, self.shown = {}, {}, {}
        self.wake = lambda: None        # the service's: a knob's thread has set its level
        self.places, self.touched = {}, [0, ""]     # where each knob and wheel stands, and what was used last (counted)

    @property
    def state(self):
        return self.holder.state

    @property
    def held(self):
        return self.state == holder.HELD

    def look(self, now, clients, inputs):
        """Who has it now. True when that changed"""
        changed = self.holder.look(clients, inputs, now)
        if changed and not self.held:
            self.let_go()
        return changed

    def due(self, now):
        """Whether a look is due by itself"""
        return self.holder.wait(now) is not None and now >= self.holder.since + holder.SETTLE

    def wait(self, now):
        """Seconds until something is due, None for never"""
        return min((w for w in (self.holder.wait(now), self.turns.wait(now)) if w is not None), default=None)

    def tick(self, now):
        self.turns.flush(now)
        self.paint()

    def gone(self, addr):
        if self.holder.gone(addr):
            self.let_go()

    def woke(self):
        if self.holder.woke():
            self.let_go()

    def close(self):
        self.let_go()
        self.holder.release()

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
        action = self.actions.get(cid, "")
        if action == "claude.run":
            # A window's focus is the desktop's, as presses.DESKTOP; a compositor that doesn't answer may be locked
            if not self.desk.open() or self.desk.locked:
                return
            argv = self.runs.opens(cid)
            if argv:
                self.start(argv)
        else:
            presses.press(action, self.desk, self.start)

    def light(self, cid):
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
            want = self.light(c["id"])
            if self.shown.get(c["id"]) == want:
                continue
            message = self.device.light(c, self.holder.layout, *want)
            if message and self.holder.send(message):
                self.shown[c["id"]] = want
