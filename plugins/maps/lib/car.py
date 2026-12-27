"""The user's own electric car (the settings' area maps, app/Prefs.qml and CarPanel.qml): how much charge a drive leaves (#6016).
The sum is app/Charge.js's too, for the window, which changes the charge at the start without asking for the way again:
car_test.py holds the two to the same answers.

An estimate, of what can be known without guessing: the distance, the speed of each step, the car's own consumption, and the
winter's extra per cent when the user has it on. Not the weather, hills, wind, load or how one drives. A stop to charge at
(chargeplan.py proposes them, #6035) counts with the charge it is left with, and the time that takes."""
import math

PLUGS = ("ccs", "chademo", "type2")         # type2: no fast charging
START, WINTER = 80, 25                      # %, until the user says otherwise
LEAST = 10                                  # %, at a charger and on arrival, until the user says otherwise
SETTLE = 300                                # seconds at a charger beside the charging: off the road, plugged in, and away


def drive(metres, seconds, ferry=False):
    """A step's metres as the car's battery feels them: at the consumption given up to 90 km/h, and over that more by the drag
    of the air, which grows with the square of the speed. In a typical car half of the consumption at 90 is drag, so 100 km/h
    takes a tenth more and 120 a third. Slower is never counted as less: the town's stops take what the speed saves.
    On a ferry the car stands."""
    if ferry or seconds <= 0:
        return 0 if ferry else metres
    kmh = metres / seconds * 3.6
    return round(metres * max(1, 0.5 + 0.6 * (min(kmh, 200) / 100) ** 2))


def _number(v, least, most):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and least <= v <= most


def read(values):
    """The car of the settings with its start and winter, or None when there is none, or none whose numbers can be used"""
    c = values.get("car")
    if not isinstance(c, dict) or not _number(c.get("usable"), 1, 500) or not _number(c.get("use"), 1, 200):
        return None
    start, winter = values.get("carStart"), values.get("carWinter")
    extra = winter if _number(winter, 0, 200) else WINTER       # what winter is when it is on
    return {"name": str(c.get("name") or "Your car"), "usable": c["usable"], "use": c["use"], "plug": c["plug"] if c.get("plug") in PLUGS else "ccs",
            "dc": c["dc"] if _number(c.get("dc"), 0, 5000) else 0, "ac": c["ac"] if _number(c.get("ac"), 0, 5000) else 0,
            "start": start if _number(start, 1, 100) else START,
            **{k: round(v) if _number(v, 0, most) else LEAST for k, v, most in (("least_stop", values.get("carLeastStop"), 50), ("least_end", values.get("carLeastEnd"), 90))},
            "extra": extra, "winter": extra if values.get("carWinterOn") is True else 0}


def fitting(car, connector, power, fast):
    """The plug (ccs+type2: either) and the least power, None for the usual, that charging points along a route are looked for with: those the car
    can't use are left out, unless a plug was asked for. Under `fast` kW those are the AC posts too, as every car takes Type 2. A car without fast
    charging has use for the slow ones"""
    if not car or connector:
        return connector, power
    if car["plug"] == "type2":
        return "type2", 11 if power is None else power
    return car["plug"] + ("+type2" if power is not None and power < fast else ""), power


def power(car, kw, percent):
    """The kW a car takes from a charger of `kw` at a charge. A simple curve for every car, as few makers publish their own: all
    of the car's greatest power up to half, falling to half of it at 80 %, and a quarter and less after that. One whose power
    isn't known is counted by its battery, as most take 1.5 times its kWh or more. AC charging (type2) doesn't slow down."""
    if car["plug"] == "type2":
        return min(kw, car["ac"] or 11)
    share = 1 if percent <= 50 else 1 - (percent - 50) / 60 if percent <= 80 else 0.25 - (percent - 80) / 100
    return min(kw, (car["dc"] or car["usable"] * 1.5) * share)


def filling(car, kw):
    """Seconds from empty to each whole per cent at a charger of `kw`: [0, …], 101 of them"""
    out = [0]
    for p in range(100):
        out.append(out[-1] + car["usable"] * 36 / power(car, kw, p + 0.5))
    return out


def between(table, start, end):
    """Seconds from one charge to another by filling()'s table, 0 when there is nothing to charge"""
    at = lambda v: table[int(v)] + (table[min(100, int(v) + 1)] - table[int(v)]) * (v - int(v))       # noqa: E731
    return max(0, at(end) - at(start))


def _whole(v):
    return math.floor(v + 0.5) if v >= 0 else None


def arrive(route, car, charging=()):
    """The charge at each place of a route of valhalla.py's, in per cent, the start first: { at: [80, 34, None], out }. None where
    it isn't enough to get to, and out how many metres from the start it runs out, None when it doesn't.
    charging: by place, None or { to: the charge it is left with, kw: the charger's }. With any, also there: by place None or
    { to, seconds: there in all }, and charging: the seconds of them all"""
    left, gone, at, out, there = car["start"], 0, [car["start"]], None, [None]
    each = car["use"] * (1 + car["winter"] / 100) / car["usable"] / 1000        # per cent a metre
    ends = [p["step"] for p in route["parts"][1:]] + [len(route["steps"])]

    def come():
        nonlocal left
        stop = charging[len(at)] if len(at) < min(len(charging), len(ends)) else None       # not where the route ends
        at.append(_whole(left))
        there.append(None)
        if stop and out is None:
            seconds = between(filling(car, stop["kw"]), left, stop["to"])
            there[-1] = {"to": max(at[-1], stop["to"]), "seconds": round(seconds + SETTLE) if seconds else 0}
            left = max(left, stop["to"])
    for i, s in enumerate(route["steps"]):
        while i == ends[len(at) - 1]:
            come()
        takes = s["drive"] * each
        if out is None and takes > left:
            out = round(gone + s["metres"] * left / takes)
        left -= takes
        gone += s["metres"]
    while len(at) < len(ends) + 1:
        come()
    return {"at": at, "out": out, **({"there": there, "charging": sum(t["seconds"] for t in there if t)} if any(charging[1:len(ends)]) else {})}


def lasts(charge, car):
    """Whether arrive()'s answer keeps to the least charges the user wants, at the chargers and on arrival"""
    enough = lambda v, least: v is not None and v >= least      # noqa: E731
    return enough(charge["at"][-1], car["least_end"]) and all(enough(v, car["least_stop"]) for v, t in zip(charge["at"], charge.get("there") or ()) if t)
