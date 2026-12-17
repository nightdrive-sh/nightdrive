"""The batteries of mice, keyboards, headphones, controllers and the like on the signal bus (#4649): every UPower
device that isn't the computer's own power supply (that is dev_power.py's battery.low). dev_battery_watch.py feeds it.

  device.battery_low {name, kind, percent, level, id, title, text, icon}
      level low at WARN_AT %, critical at LAST_AT %, each once until the battery has been charged or changed

Some devices have no percentages, only steps (a Logitech mouse over Bluetooth: UPower's BatteryLevel). UPower makes up
a percentage for them, which is never used: their steps low and critical are the two levels, and percent is null.

A device may be there twice, from the kernel's driver and from BlueZ, or first from one and then from the other as it
connects. The driver's word counts: an MX Vertical that says low is 100 % to BlueZ, always. So BlueZ neither speaks for
a device the driver has, nor arms again a warning the driver's level gave.

The level given is kept on disk by the device's address or serial, so one that sleeps and comes back, a restart and a
login don't warn again. A device already low when first seen does warn. A state of unknown (a keyboard over BlueZ) is
taken as draining: only one that says it charges is left alone, and then its notification is taken away.
"""
import json, os, re

WARN_AT = 20        # % : level low
LAST_AT = 10        # % : level critical
MARGIN = 5          # % a level must be passed by on the way up before it may warn again
APP = "Battery"     # the notification's app and tag, as devices.json's template has them: clear() takes it away by them

# UPower's Device.State and Device.BatteryLevel
CHARGING, FULL, PENDING_CHARGE = 1, 4, 5
LEVEL_UNKNOWN, LEVEL_NONE, LEVEL_LOW, LEVEL_CRITICAL, LEVEL_NORMAL = 0, 1, 3, 4, 6
RANK = {"": 0, "low": 1, "critical": 2}

# UPower's Device.Type → (kind, its Lucide icon); any other is "device"
KINDS = {5: ("mouse", "mouse"), 6: ("keyboard", "keyboard"), 7: ("phone", "smartphone"), 8: ("phone", "smartphone"),
         9: ("media player", "music"), 10: ("tablet", "tablet"), 11: ("computer", "laptop"),
         12: ("controller", "gamepad-2"), 13: ("pen", "pen-tool"), 14: ("touchpad", "touchpad"),
         17: ("headset", "headphones"), 18: ("speaker", "speaker"), 19: ("headphones", "headphones"),
         22: ("remote", "battery-low"), 23: ("printer", "printer"), 25: ("camera", "camera"), 26: ("watch", "watch")}
OTHER = ("device", "battery-low")
MAC = re.compile(r"(?:[0-9a-f]{2}[:_-]){5}[0-9a-f]{2}", re.I)


def state_file():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "nightdrive", "device-batteries.json")


def ident(p):
    """What tells the device apart, the same from the kernel's driver and from BlueZ: its address, from either's serial
    or path, else its serial. With neither its name, as the path's number (hidpp_battery_3) changes at each connect."""
    for k in ("Serial", "NativePath"):
        m = MAC.search(p.get(k) or "")
        if m:
            return re.sub("[^0-9a-f]", "", m.group().lower())
    return re.sub("[^0-9a-z]+", "-", (p.get("Serial") or f"{p.get('Type', 0)}-{p.get('Model', '')}").lower()).strip("-")


def reading(p):
    """UPower's properties → (percent or None, step or None), or None when it says nothing: a device that has just
    connected or sleeps has no level yet, or 0 %."""
    if p.get("PowerSupply") or p.get("Type") == 1 or not p.get("IsPresent", True):
        return None
    step = p.get("BatteryLevel", LEVEL_NONE)
    if step == LEVEL_NONE:
        pct = round(p.get("Percentage", 0))
        return (pct, None) if pct > 0 else None
    # No level is still worth knowing while it charges: some mice then tell only that
    return (None, step) if step != LEVEL_UNKNOWN or charges(p) else None


def from_bluez(p):
    return (p.get("NativePath") or "").startswith("/org/bluez/")


def charges(p):
    return p.get("State") in (CHARGING, FULL, PENDING_CHARGE)


class Batteries:
    """send(topic, data) sends and says whether the bus took it; clear(tag) takes the notification away."""

    def __init__(self, send, clear, path=None):
        self.send, self.clear = send, clear
        self.path = path or state_file()
        self.given = self.load()     # id → {"level": low | critical, "card": it may still show, "charged": see kept(),
        #      "driver": the kernel's driver said it, not BlueZ}

    def load(self):
        try:
            with open(self.path) as f:
                d = json.load(f)
            return {k: v for k, v in d.items() if isinstance(v, dict) and v.get("level") in ("low", "critical")}
        except (OSError, ValueError, AttributeError):
            return {}

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self.given, f)
            os.replace(tmp, self.path)
        except OSError as e:
            print(f"devices: {self.path}: {e.strerror}", flush=True)

    def update(self, devices):
        """Every device's properties as UPower has them now → False when the bus didn't take a warning: try again."""
        seen = {}
        for p in devices:
            r = reading(p)
            if r:
                key = ident(p)
                if from_bluez(p) and (key in seen or self.given.get(key, {}).get("driver")):
                    continue
                if key not in seen or from_bluez(seen[key][0]):
                    seen[key] = (p, r)
        before = json.dumps(self.given)
        ok = all([self.device(key, p, *r) for key, (p, r) in seen.items()])
        if json.dumps(self.given) != before:
            self.save()
        return ok

    def device(self, key, p, pct, step):
        g = self.given.get(key)
        if charges(p):
            if g:
                self.take_away(key, g)
                g["charged"] = True
            # Full enough again already: the next drop warns
            if g and self.kept(g, pct, step) == "":
                del self.given[key]
            return True
        if g:
            level = self.kept(g, pct, step)
            g["charged"] = False
            if level == "":
                self.take_away(key, g)     # its battery was changed, or it charged while away
                del self.given[key]
            else:
                g["level"] = level
        had = self.given.get(key, {}).get("level", "")
        now = self.level(pct, step)
        if RANK[now] <= RANK[had]:
            return True
        if had:
            self.take_away(key, self.given[key])    # the second comes as new, with its sound, not as the first's update
        if not self.send("device.battery_low", self.data(key, p, pct, now)):
            return False
        self.given[key] = {"level": now, "card": True, "charged": False, "driver": not from_bluez(p)}
        return True

    @staticmethod
    def level(pct, step):
        if pct is None:
            return {LEVEL_LOW: "low", LEVEL_CRITICAL: "critical"}.get(step, "")
        return "critical" if pct <= LAST_AT else "low" if pct <= WARN_AT else ""

    @staticmethod
    def kept(g, pct, step):
        """The level that still counts as given, "" once the battery is up again."""
        if pct is not None:
            if pct > WARN_AT + MARGIN:
                return ""
            return "low" if pct > LAST_AT + MARGIN else g["level"]
        # A battery recovers a little at rest, so a step up to normal alone is no charge: it must have charged since,
        # or be better than normal (new batteries)
        if step > LEVEL_NORMAL or (step == LEVEL_NORMAL and g.get("charged")):
            return ""
        return g["level"]

    def take_away(self, key, g):
        if g.get("card"):
            g["card"] = False
            self.clear("device-battery-" + key)

    @staticmethod
    def data(key, p, pct, level):
        kind, icon = KINDS.get(p.get("Type"), OTHER)
        name = p.get("Model") or kind.capitalize()
        words = "battery almost empty" if level == "critical" else "battery low"
        return {"name": name, "kind": kind, "percent": pct, "level": level, "id": key,
                "title": f"{kind.capitalize()} {words}",
                "text": f"{name}: {words}" if pct is None else f"{name}: {pct} % left", "icon": icon}
