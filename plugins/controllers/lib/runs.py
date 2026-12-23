"""Claude's runs on the pads: each pad with the action claude.run shows one, its state as its colour, and a press opens it.

A run keeps its pad until it ends, so a pad under the finger never turns into another run; the next one takes the first
pad free. Past the last pad they wait in the order they started."""
import re

# A session's status (config/signals/sessions.json) -> (colour, pulsing). asking: a question or a permission waits for you;
# waiting: its turn is over with no ✅, so it is yours too, but nothing stands still for it
LOOKS = {"working": ((164, 92, 255), False), "asking": ((255, 140, 30), True), "waiting": ((255, 140, 30), False),
         "done": ((0, 255, 0), False)}
WINDOW = re.compile(r"0x[0-9a-f]+")


class Runs:
    def __init__(self):
        self.runs = {}        # session id -> its signal's data, in the order they came
        self.pads = {}        # control id -> session id

    def update(self, signals):
        for m in sorted(signals, key=lambda m: m.get("ts") or 0):
            d = m.get("data") or {}
            sid = d.get("id") or m.get("key")
            if not sid:
                continue
            # One with neither a task nor a window can't be opened: a project manager inside Tasks, not a run
            if d.get("status") in LOOKS and (d.get("task") or d.get("window")):
                self.runs[sid] = d
            else:
                self.runs.pop(sid, None)

    def clear(self):
        """The bus went: what it said may no longer be so"""
        self.runs = {}

    def place(self, controls):
        """The pads that show runs now, in order"""
        self.pads = {c: s for c, s in self.pads.items() if c in controls and s in self.runs}
        waiting = [s for s in self.runs if s not in self.pads.values()]
        for c in controls:
            if c not in self.pads and waiting:
                self.pads[c] = waiting.pop(0)

    def look(self, control):
        """(colour, pulsing) of a pad, None with no run"""
        run = self.runs.get(self.pads.get(control))
        return LOOKS[run["status"]] if run else None

    def name(self, control):
        """The run's own name, "" with no run"""
        return str((self.runs.get(self.pads.get(control)) or {}).get("name") or "")

    def state(self, control):
        return (self.runs.get(self.pads.get(control)) or {}).get("status", "")

    def opens(self, control):
        """The command that opens the pad's run: its terminal's window, or its task in Tasks. The window first: only a
        run inside Tasks has none, and a terminal's #42 may be some other tracker's number"""
        run = self.runs.get(self.pads.get(control)) or {}
        if WINDOW.fullmatch(str(run.get("window") or "")):
            return ["hyprctl", "dispatch", 'hl.dsp.focus({ window = "address:%s" })' % run["window"]]
        if run.get("task"):
            return ["tasks", "task", str(int(run["task"]))]
        return None
