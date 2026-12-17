"""Displays plugged in and out, from Hyprland's socket2 (Dashboard #3758): a handler of hyprland.py's.

  display.added {name, description}    monitoraddedv2>>ID,NAME,DESCRIPTION
  display.removed {name, description}  monitorremovedv2>>ID,NAME,DESCRIPTION

Only the v2 events: Hyprland sends both versions, and v2 carries the make and model. The signal's key is the
connector (devices.json), so two displays are two keys.

A cable that flickers (a DisplayPort link retraining, a dock waking) takes a display away and back within a moment:
a removal waits SETTLE_S, and one the same display comes back in drops both, so a rule on "when I plug in the monitor"
doesn't run for nothing. An addition goes at once.
"""
import time

SETTLE_S = 3.0      # s a removal waits for the display to come back


class Displays:
    """send(topic, data, kind) sends; now() is the clock (monotonic)."""

    def __init__(self, send, now=None):
        self.send = send
        self.now = now or time.monotonic
        self.pending = {}         # name: (due, data) of a removal not sent yet

    def start(self, clients, active, workspace, monitor):
        """hyprland.py's start: the displays there are now aren't news, so nothing is sent."""
        self.pending = {}

    def line(self, raw):
        name, _, data = raw.rstrip("\n").partition(">>")
        if name not in ("monitoraddedv2", "monitorremovedv2"):
            return
        _id, conn, desc = (data.split(",", 2) + ["", ""])[:3]
        if not conn:
            return
        signal = {"name": conn, "description": desc}
        if name == "monitorremovedv2":
            self.pending[conn] = (self.now() + SETTLE_S, signal)
        elif self.pending.pop(conn, None) is None:
            self.send("display.added", signal)

    def due(self):
        return min((d for d, _ in self.pending.values()), default=None)

    def tick(self):
        now = self.now()
        for conn, (d, signal) in list(self.pending.items()):
            if d <= now:
                del self.pending[conn]
                self.send("display.removed", signal)
