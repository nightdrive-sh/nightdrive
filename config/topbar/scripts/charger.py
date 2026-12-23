#!/usr/bin/python3 -I
"""A charger that is plugged in but too weak: the battery drains all the same (#5854).

  charger.py            JSON: read() below, with the text for the menus
  charger.py --weak     exit 0 when it is too weak (the top bar's status script)

Imported by sysinfo (the battery menu, Settings › Battery) and by the device sensor (battery.charger_weak).

What the kernel gives (/sys/class/power_supply), as machines differ:
  Asahi (macsmc)   power_now is signed, negative as the battery drains; status can say Charging all the while. The
                   charger's negotiated power is macsmc-ac's input_power_limit, what really comes in is in hwmon
  a PC (ACPI)      power_now has no sign: the status says which way it goes. USB-C's negotiated voltage and current are
                   in ucsi-source-psy-*, when the firmware has UCSI

The charge limit is no weak charger: at it (or full) the battery rests, "Not charging", and with no power going out.
"""
import glob, json, os, sys, time

CLASS = os.environ.get("NIGHTDRIVE_SYS_CLASS") or "/sys/class"   # made-up files in the tests and the sandbox
FLOOR_W = 1.0       # W out of the battery that counts as draining: a resting one shows a few tenths
MIN_OFFER_W = 2.5   # W: UCSI says 5 V 0.1 A for a charger it knows nothing of
USB_ONLY_W = 10.0   # W a USB-C source must offer to count while the mains supply says offline: a phone offers less
HOLD_S = 30         # s a change must hold: a peak in the load drains the battery with a good charger too
HOLD_READS = 3      # and in how many readings (the bar's come every 10 s)
GAP_S = 45          # s without a reading (asleep, nothing asked) after which the ones before it don't count
RESUME_GAP = 5      # % under the limit where charging starts again, when the machine doesn't say


def rd(*path):
    try:
        with open(os.path.join(*path)) as f:
            return f.read().strip()
    except (OSError, UnicodeDecodeError):   # some files answer ENODEV while nothing is plugged in
        return ""


def num(*path):
    try:
        return int(rd(*path))
    except ValueError:
        return None


def watts(d, volts, amps):
    v, a = num(d, volts), num(d, amps)
    return v * a / 1e12 if v is not None and a is not None else None


def supplies():
    """The machine's own batteries and what feeds it, without a mouse's battery (scope Device) or a UPS."""
    found = [d for d in sorted(glob.glob(CLASS + "/power_supply/*")) if rd(d, "scope") != "Device"]
    return ([d for d in found if rd(d, "type") == "Battery"],
            [d for d in found if rd(d, "type") not in ("Battery", "UPS", "")])


def offered(d):
    """The power a source has negotiated in W, or None when it doesn't say."""
    limit = num(d, "input_power_limit")
    w = limit / 1e6 if limit else watts(d, "voltage_now", "current_now") or watts(d, "voltage_now", "current_max")
    return w if w and w >= MIN_OFFER_W else None


def plugged(sources):
    """(a charger feeds the machine, the W it offers or None)"""
    on = [d for d in sources if (num(d, "online") or 0) > 0]
    offer = max((w for w in map(offered, on) if w), default=None)
    mains = [d for d in sources if rd(d, "type") == "Mains"]
    if mains and not any(d in on for d in mains):
        return (offer or 0) >= USB_ONLY_W, offer
    return bool(on), offer


def flow(d):
    """One battery: W out of it (0: at rest, below 0: into it), or None when it drains but doesn't say how much."""
    status, pct = rd(d, "status"), num(d, "capacity")
    p = num(d, "power_now")
    p = p / 1e6 if p is not None else watts(d, "voltage_now", "current_now")
    end = num(d, "charge_control_end_threshold") or 100
    start = num(d, "charge_control_start_threshold") or 0
    if "[force-discharge]" in rd(d, "charge_behaviour"):
        return 0.0          # drained on purpose
    if end < 100 and pct is not None and pct >= end:
        return 0.0          # a lowered limit: some machines drain the battery down to it (80.9 % reads 80)
    if p is not None and p < 0:
        return -p
    if status == "Discharging":
        return p
    if status == "Not charging":
        resume = start if 0 < start < end else end - RESUME_GAP
        return p or 0.0 if pct is not None and pct < resume else 0.0
    return -(p or 0.0) if status == "Charging" else 0.0


def measured_in():
    """What really comes in from the charger, in W, where a sensor tells it (Asahi's SMC)."""
    for h in glob.glob(CLASS + "/hwmon/hwmon*"):
        if rd(h, "name") != "macsmc_hwmon":
            continue
        for label in glob.glob(h + "/power*_label"):
            if rd(label) == "AC Input Power":
                v = num(label.replace("_label", "_input"))
                return v / 1e6 if v is not None else None
    return None


def reading():
    """This moment: {online, draining, offered_w, in_w, drain_w}; the last three None when not known."""
    batteries, sources = supplies()
    online, offer = plugged(sources)
    flows = [flow(d) for d in batteries] if online else []
    # With two batteries one may charge as the other drains: what counts is what leaves them together
    net = sum(w for w in flows if w is not None)
    draining = net >= FLOOR_W or (None in flows and net >= 0)
    return {"online": online, "draining": draining, "offered_w": offer if online else None,
            "in_w": measured_in() if online else None, "drain_w": net if draining and None not in flows else None}


def percent():
    """The first battery's charge, the one the top bar shows."""
    return next((num(d, "capacity") for d in supplies()[0]), None)


def settle(old, draining, now):
    """The state kept between readings, {weak, since, reads, seen}: weak turns once the opposite has held."""
    if not old or not 0 <= now - old["seen"] <= GAP_S:
        old = {"weak": False, "since": None, "reads": 0}
    if draining == old["weak"]:
        return {"weak": old["weak"], "since": None, "reads": 0, "seen": now}
    since = now if old["since"] is None else old["since"]
    reads = old["reads"] + 1
    if now - since >= HOLD_S and reads >= HOLD_READS:
        return {"weak": draining, "since": None, "reads": 0, "seen": now}
    return {"weak": old["weak"], "since": since, "reads": reads, "seen": now}


def describe(r):
    """The menus' line. "Used" only where what comes in is measured: what a charger offers isn't all taken."""
    w = lambda v: f"{int(v + 0.5)} W"
    if r["drain_w"] is None:
        more = f"{w(r['offered_w'])} charger" if r["offered_w"] else "the battery still drains"
    elif r["in_w"] is not None:
        more = f"{w(r['in_w'])} in, {w(r['in_w'] + r['drain_w'])} used"
    else:
        more = (f"{w(r['offered_w'])} charger, " if r["offered_w"] else "") + f"{w(r['drain_w'])} from the battery"
    return "Charger too weak: " + more


def read():
    """The reading with `weak` (it has held) and `text`, "" unless weak. The state is one file, so the bar, the menu and
    the sensor agree; without a runtime folder nothing is remembered, and nothing is ever weak."""
    r = reading()
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), "nightdrive-charger.json")
    r["weak"] = False
    if not r["online"]:
        try: os.unlink(path)     # the next charger starts afresh
        except OSError: pass
    elif os.path.isabs(path):
        try:
            with open(path) as f: old = json.load(f)
            old = old if {"weak", "since", "reads", "seen"} <= set(old) else None
        except (OSError, ValueError, TypeError): old = None
        # CLOCK_BOOTTIME runs on while asleep, so a night's sleep is a gap and not a hold
        new = settle(old, r["draining"], time.clock_gettime(time.CLOCK_BOOTTIME))
        r["weak"] = new["weak"]
        try:
            with open(f"{path}.{os.getpid()}", "w") as f: json.dump(new, f)
            os.replace(f"{path}.{os.getpid()}", path)
        except OSError: pass
    r["text"] = describe(r) if r["weak"] else ""
    return r


if __name__ == "__main__":
    now = read()
    if "--weak" in sys.argv[1:]:
        sys.exit(0 if now["weak"] else 1)
    print(json.dumps(now))
