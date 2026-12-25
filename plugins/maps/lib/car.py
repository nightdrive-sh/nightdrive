"""The user's own electric car (the settings' area maps, app/Prefs.qml and CarPanel.qml): how much charge a drive leaves (#6016).
The sum is app/Charge.js's too, for the window, which changes the charge at the start without asking for the way again:
car_test.py holds the two to the same answers.

An estimate, of what can be known without guessing: the distance, the speed of each step, the car's own consumption, and the
winter's extra per cent when the user has it on. Not the weather, hills, wind, load or how one drives, nor charging at a stop."""
import math

PLUGS = ("ccs", "chademo", "type2")         # type2: no fast charging
START, WINTER = 80, 25                      # %, until the user says otherwise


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
    return {"name": str(c.get("name") or "Your car"), "usable": c["usable"], "use": c["use"], "plug": c["plug"] if c.get("plug") in PLUGS else "ccs",
            "dc": c["dc"] if _number(c.get("dc"), 0, 5000) else 0, "ac": c["ac"] if _number(c.get("ac"), 0, 5000) else 0,
            "start": start if _number(start, 1, 100) else START,
            "winter": (winter if _number(winter, 0, 200) else WINTER) if values.get("carWinterOn") is True else 0}


def fitting(car, connector, power, fast):
    """The plug (ccs+type2: either) and the least power, None for the usual, that charging points along a route are looked for with: those the car
    can't use are left out, unless a plug was asked for. Under `fast` kW those are the AC posts too, as every car takes Type 2. A car without fast
    charging has use for the slow ones"""
    if not car or connector:
        return connector, power
    if car["plug"] == "type2":
        return "type2", 11 if power is None else power
    return car["plug"] + ("+type2" if power is not None and power < fast else ""), power


def arrive(route, car):
    """The charge at each place of a route of valhalla.py's, in per cent, the start first: { at: [80, 34, None], out }. None where
    it isn't enough to get to, and out how many metres from the start it runs out, None when it doesn't"""
    left, gone, at, out = car["start"], 0, [car["start"]], None
    each = car["use"] * (1 + car["winter"] / 100) / car["usable"] / 1000        # per cent a metre
    ends = [p["step"] for p in route["parts"][1:]] + [len(route["steps"])]
    for i, s in enumerate(route["steps"]):
        while i == ends[len(at) - 1]:
            at.append(left)
        takes = s["drive"] * each
        if out is None and takes > left:
            out = round(gone + s["metres"] * left / takes)
        left -= takes
        gone += s["metres"]
    at += [left] * (len(ends) + 1 - len(at))
    return {"at": [math.floor(v + 0.5) if v >= 0 else None for v in at], "out": out}
