"""The demo's routes in the Maps view (#6114): ways drawn as gentle bends between made-up places, in the shape `maps route` answers. No
route service is asked."""
import math

SPEED = {"car": 21, "bike": 4.7, "foot": 1.3}       # metres a second
ROAD = 1.18             # a road's length to that as the crow flies
POINTS = 60             # of a line, a part
CAR = {"name": "Example EV", "usable": 60, "use": 18, "plug": "ccs", "dc": 150, "ac": 11, "start": 80, "extra": 25, "winter": 0, "least_stop": 10, "least_end": 10}


def _apart(a, b):
    return math.hypot((b[0] - a[0]) * 111320 * math.cos(math.radians(a[1])), (b[1] - a[1]) * 111320)


def _bend(a, b, aside):
    """From a to b, (lng, lat) each, as far aside in its middle as `aside` of its length, with a wave of its own"""
    dx, dy, out = b[0] - a[0], b[1] - a[1], []
    for i in range(POINTS + 1):
        t = i / POINTS
        off = aside * math.sin(math.pi * t) + 0.012 * math.sin(5 * math.pi * t)
        out.append([round(a[0] + dx * t - dy * off * 2, 5), round(a[1] + dy * t + dx * off / 2, 5)])
    return out


def _way(places, mode, aside, via, slower):
    line, parts, steps = [], [], []
    for a, b in zip(places, places[1:]):
        metres = round(_apart(a, b) * ROAD * slower)
        parts.append({"metres": metres, "seconds": round(metres / SPEED[mode]), "step": len(steps), "point": len(line)})
        steps.append({"drive": metres, "metres": metres})
        line += _bend(a, b, aside)
    xs, ys = [p[0] for p in line], [p[1] for p in line]
    hold = [[p[1], p[0], None] for p in line[::max(1, len(line) // 20)]][:64]
    return {"metres": sum(p["metres"] for p in parts), "seconds": sum(p["seconds"] for p in parts), "toll": False, "ferry": False, "via": via, "line": line,
            "steps": steps, "parts": parts, "box": [min(xs), min(ys), max(xs), max(ys)], "hold": hold}


def ways(args, jams):
    """cli.py's answer to mapsroute.asked's arguments; jams: { items, kinds, sources, covers } of the demo's traffic"""
    mode = next(a for a in args if a.startswith("--mode="))[7:]
    first, last = args[-2:]
    places = [[float(v) for v in reversed(p.split(","))] for p in (first, *(a[6:] for a in args if a.startswith("--via=")), last)]
    routes = [_way(places, mode, 0.05, "Example Road", 1)]
    if len(places) == 2:
        routes.append(_way(places, mode, -0.12, "Shore Road", 1.09))
    held = next((a[7:] for a in args if a.startswith("--hold=")), None)
    out = {"mode": mode, "routes": routes, **({"held": 0} if held and len(places) == 2 else {})}
    if mode == "car":
        out["car"] = dict(CAR)
        out["traffic"] = [{**jams, "items": [{**i, "metres": round(r["metres"] * (0.2 + 0.3 * n))} for n, i in enumerate(jams["items"])], "trouble": "", "here": True, "all": True}
                          for r in routes]
    return out
