"""A game controller read from Linux's input devices (evdev): which ones there are, and what comes from one as the controls
of its device file (../devices/xbox.json, whose `keys`, `hat` and `axes` are the kernel's names).

Whether one is there is read from /sys, so it isn't opened, and nothing of it is read, while a game has it."""
import glob
import os

try:
    import evdev
    from evdev import ecodes
except ImportError:         # python3-evdev (packages.txt) isn't installed: no game controller, the rest as before
    evdev = ecodes = None

SYS, DEV = "/sys/class/input", "/dev/input"
BTN_SOUTH = 0x130           # A: what tells a game controller from the other devices it makes (its keyboard, its mouse)
MADE = "/devices/virtual/input/"    # a program's own (uinput): Steam's copy of a controller, never one in the hand
PULLED, LET = 0.5, 0.3      # how far a trigger goes to count as a press, and to count as let go
PUSHED, CENTRED = 0.55, 0.35        # the same for a stick's direction
SLACK = 0.15                # a stick's own play about its middle


def text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def has_key(bits, code):
    """Whether /sys's key bitmap (hex words, the highest first) has a key"""
    words = bits.split()
    at = code // 64
    try:
        return at < len(words) and bool(int(words[-1 - at], 16) >> code % 64 & 1)
    except ValueError:
        return False


def find(match, sys=SYS, dev=DEV):
    """The device files of the controllers there are: by the maker, or a name of its kind on one of another maker's"""
    out = []
    for d in glob.glob(os.path.join(sys, "event*")):
        name = text(f"{d}/device/name").lower()
        ours = text(f"{d}/device/id/vendor").lower() in match["vendors"] or any(n in name for n in match["names"])
        if ours and has_key(text(f"{d}/device/capabilities/key"), BTN_SOUTH) and MADE not in os.path.realpath(d):
            out.append(os.path.join(dev, os.path.basename(d)))
    return sorted(out)


class Reader:
    """One controller, ours alone while it is open (EVIOCGRAB). read() gives ("press", control, 0-1), ("release", control)
    and ("move", control, x, y), a stick's place from -1 to 1, right and down"""

    def __init__(self, path, controls, make=None):
        """OSError when it can't be had: another program has it, or it has just gone"""
        self.path, self.controls = path, controls
        self.dev = (make or evdev.InputDevice)(path)
        try:
            if self.dev.active_keys():
                # A button down as it is taken would stay down for whoever read it until now (Steam)
                raise OSError("a button is held")
            self.dev.grab()
        except OSError:
            self.dev.close()
            raise
        self.keys, self.axes, self.sticks, self.down = {}, {}, {}, set()
        have = {code: info for code, info in self.dev.capabilities().get(ecodes.EV_ABS, [])}
        code = ecodes.ecodes.get
        for c in controls:
            for k in c.get("keys", ()):
                self.keys[code(k)] = c
            if "hat" in c:
                name, way = c["hat"]
                self.axes.setdefault(code(name), []).append(("hat", c, way))
            # The first of its axes the controller has: Bluetooth and a cable name them differently
            for names in c.get("axes", ()):
                codes = [code(n) for n in names]
                if all(n in have for n in codes):
                    if c["for"] == "move":
                        self.sticks[c["id"]] = [0.0, 0.0]
                        for i, n in enumerate(codes):
                            self.axes.setdefault(n, []).append(("stick", c, i))
                    else:
                        self.axes.setdefault(codes[0], []).append(("pull", c, None))
                    break
        self.info = have
        if any(self.off(how, c, arg, n) for n, to in self.axes.items() for how, c, arg in to if n in have):
            self.dev.close()
            raise OSError("a trigger or the d-pad is held")

    def off(self, how, c, arg, code):
        """Whether a trigger or the d-pad is held as it is taken: its press was the game's"""
        value = self.info[code].value
        return how == "hat" and value * arg > 0 or how == "pull" and self.place(code, value, False) > PULLED

    def fileno(self):
        return self.dev.fd

    def place(self, code, value, middle):
        """An axis's value as -1 to 1 about its middle, or 0 to 1 from its end"""
        lo, hi = self.info[code].min, self.info[code].max
        v = (value - lo) / ((hi - lo) or 1)
        return max(-1.0, min(1.0, 2 * v - 1)) if middle else max(0.0, min(1.0, v))

    def read(self):
        """OSError once it has gone"""
        out = []
        for e in self.dev.read():
            if e.type == ecodes.EV_KEY and e.code in self.keys and e.value in (0, 1):
                out += self.set(self.keys[e.code], bool(e.value))
            elif e.type == ecodes.EV_ABS:
                for how, c, arg in self.axes.get(e.code, ()):
                    out += self.moved(how, c, arg, e.code, e.value)
            elif e.type == ecodes.EV_SYN and e.code == ecodes.SYN_DROPPED:
                out += self.lost()      # events were lost: nothing is held any more, rather than for ever
        return out

    def moved(self, how, c, arg, code, value):
        if how == "hat":
            return self.set(c, value * arg > 0)
        if how == "pull":
            v = self.place(code, value, False)
            return self.set(c, v > (LET if c["id"] in self.down else PULLED), v)
        at = self.sticks[c["id"]]
        v = self.place(code, value, True)
        at[arg] = 0.0 if abs(v) < SLACK else v
        return [("move", c, *at)]

    def set(self, c, down, value=1.0):
        if down == (c["id"] in self.down):
            return []
        (self.down.add if down else self.down.discard)(c["id"])
        return [("press", c, value) if down else ("release", c)]

    def lost(self):
        """Everything let go"""
        out = [("release", c) for c in self.controls if c["id"] in self.down]
        self.down.clear()
        for c in self.controls:
            if any(self.sticks.get(c["id"], ())):
                self.sticks[c["id"]][:] = [0.0, 0.0]
                out.append(("move", c, 0.0, 0.0))
        return out

    def close(self):
        """Given back: closing lets go of the grab too"""
        try:
            self.dev.close()
        except OSError:
            pass


def direction(x, y, was=""):
    """up, down, left or right of a stick, "" in its middle; it stays at `was` until it is nearer the middle"""
    if was:
        along = {"up": -y, "down": y, "left": -x, "right": x}[was]
        if along > CENTRED and along >= max(abs(x), abs(y)) * 0.8:
            return was
    if max(abs(x), abs(y)) < PUSHED:
        return ""
    if abs(x) > abs(y):
        return "right" if x > 0 else "left"
    return "down" if y > 0 else "up"
