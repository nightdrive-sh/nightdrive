"""nightdrive testwin's slots (#4213): where each test window is on the test screen, kept in files so that sessions
running testwin side by side share them, and where a new one fits. The screen and the windows are testwin's."""
import fcntl
import os

PREFIX = "HEADLESS-AGENT-"   # the test screens (outputs), one per scale: HEADLESS-AGENT-X100
WINDOW = "TESTWIN-"          # a test window's name: TESTWIN-<testwin's pid>
DIR = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "nightdrive", "testwin")
WIN_DIR = os.path.join(DIR, "win")   # a test window's slot: "<output> <x> <y> <width> <height> <scale> <pid>"
SCREEN_PX = (3840, 2160)  # a test screen's pixels, a 4K display's: four windows of 1400x900 at scale 1, one at 2
GAP = 20                  # px between slots


def slot_path(name):
    return os.path.join(WIN_DIR, name)


def read_slot(name):
    """A test window's slot: {output, x, y, w, h, scale, pid} (x, y from its screen's corner), and owner (testwin's
    own pid), kept (--keep) and software (drawn without the GPU) when written with them, or None."""
    try:
        with open(slot_path(name)) as f:
            fields = f.read().split()
        out, x, y, w, h, s, pid = fields[:7]
        d = {"output": out, "x": int(x), "y": int(y), "w": int(w), "h": int(h), "scale": float(s), "pid": int(pid)}
        if len(fields) >= 9:      # an older testwin's slot has neither
            d["owner"], d["kept"], d["software"] = int(fields[7]), fields[8] == "1", fields[9:] == ["1"]
        return d
    except (OSError, ValueError):
        return None


def write_slot(name, d):
    tmp = slot_path(name) + ".tmp"
    with open(tmp, "w") as f:
        # test-display.lua reads only the first five fields: the rest are testwin's own
        extra = f' {d["owner"]} {1 if d.get("kept") else 0} {1 if d.get("software") else 0}' if "owner" in d else ""
        f.write(f'{d["output"]} {d["x"]} {d["y"]} {d["w"]} {d["h"]} {d["scale"]:g} {d["pid"]}{extra}\n')
    os.replace(tmp, slot_path(name))


def slots():
    """Every test window's slot, by name."""
    try:
        names = [n for n in os.listdir(WIN_DIR) if n.startswith(WINDOW) and "." not in n]
    except FileNotFoundError:
        return {}
    return {n: d for n in names if (d := read_slot(n))}


class Lock:
    """One testwin at a time makes the test screen and picks a slot: sessions run it side by side."""
    def __enter__(self):
        os.makedirs(DIR, mode=0o700, exist_ok=True)
        os.makedirs(WIN_DIR, mode=0o700, exist_ok=True)
        self.f = open(os.path.join(DIR, ".lock"), "w")
        fcntl.flock(self.f, fcntl.LOCK_EX)

    def __exit__(self, *_):
        self.f.close()


def screen_name(scale):
    return f"{PREFIX}X{round(scale * 100)}"


def screen_size(scale):
    """A test screen's size in logical px: the same pixels at any scale."""
    return int(SCREEN_PX[0] / scale), int(SCREEN_PX[1] / scale)


def free_spot(taken, w, h, sw, sh):
    """The top-most, then left-most place for a w x h slot on a sw x sh screen beside the taken ones, or None: each
    candidate's corner is the screen's or just past another slot's edge."""
    xs = sorted({0} | {t["x"] + t["w"] + GAP for t in taken})
    ys = sorted({0} | {t["y"] + t["h"] + GAP for t in taken})
    for y in ys:
        for x in xs:
            if x + w > sw or y + h > sh:
                continue
            if not any(x < t["x"] + t["w"] + GAP and t["x"] < x + w + GAP and
                       y < t["y"] + t["h"] + GAP and t["y"] < y + h + GAP for t in taken):
                return x, y
    return None
