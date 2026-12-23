"""The devices as data (../devices/*.json): each control's place on the drawing, what it sends and the action it starts with.
Reads a MIDI device's messages as its controls, and says which message lights a pad; a game controller's are gamepad.py's.
A new controller is a new file there; what a file may hold is what these two read."""
import glob
import json
import os

# NIGHTDRIVE_CONTROLLERS_DEVICES: another folder of them, for the tests
DEVICES = os.environ.get("NIGHTDRIVE_CONTROLLERS_DEVICES") or os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "devices")


def topic(device, control):
    """A control's signal: launchkey.pad.5, launchkey.play"""
    word = control.rstrip("0123456789")
    n = control[len(word):]
    return f"{device.signal}.{word}" + (f".{n}" if n else "")


class Device:
    def __init__(self, data):
        self.data = data
        self.id, self.name, self.signal = data["id"], data["name"], data["signal"]
        self.owner, self.start = data["owner"], data.get("start", {})
        self.controls = {c["id"]: c for c in data["controls"]}
        self.midi, self.pad = data.get("midi"), data.get("pad")     # one of the two: a MIDI controller, or a game's (gamepad.py)
        self.by_midi = {}
        if not self.midi:
            return
        for c in data["controls"]:
            for m in c["midi"]:
                self.by_midi[(m["port"], m["type"], m.get("channel"), m.get("number"))] = c
        r = self.midi["layout"]["report"]
        self.report = (r["port"], r["type"], r["channel"], r["number"])

    def port(self, name):
        """Which of the device's ports a MIDI input is ("client name:port name"), or None"""
        n = name.lower()
        for port, want in self.midi["ports"].items():
            if all(w in n for w in want["has"]) and not any(w in n for w in want.get("not", ())):
                return port
        return None

    def read(self, port, message):
        """A message as ("turn", control, 0-1), ("press", control, 0-1), ("layout", name or None), or None for what no
        control sends: the keys above all, whose notes are never looked at"""
        status, ch, a, b = message[0] & 0xF0, (message[0] & 15) + 1, message[1], message[2]
        kind = {0x80: "note", 0x90: "note", 0xB0: "cc", 0xE0: "bend"}.get(status)
        if (port, kind, ch, a) == self.report:
            return "layout", self.midi["layout"]["values"].get(str(b))
        if kind == "bend":
            c, value = self.by_midi.get((port, "bend", None, None)), (a | b << 7) / 16383
        else:
            # A control without a channel is any's: the keys' port sends on the one the user picked on the device
            c = self.by_midi.get((port, kind, ch, a)) or self.by_midi.get((port, kind, None, a))
            value = 0 if status == 0x80 else b / 127
        if not c:
            return None
        if c["for"] == "turn":
            return "turn", c, value
        return ("press", c, value) if value > 0 else None      # a button and a pad act as they go down

    def light(self, control, layout, colour, pulse=False):
        """The message that gives a pad its palette colour in the pads' layout, None when it can't be lit there"""
        channel = self.midi["lights"]["pulse" if pulse else "steady"].get(layout)
        note = next((m["number"] for m in control["midi"] if m.get("layout") == layout), None)
        return None if channel is None or note is None else (0x90 | channel - 1, note, colour)

    def lit(self):
        return [c for c in self.controls.values() if c.get("light")]


def load(folder=DEVICES):
    out = []
    for p in sorted(glob.glob(os.path.join(folder, "*.json"))):
        with open(p, encoding="utf-8") as f:
            out.append(Device(json.load(f)))
    return out
