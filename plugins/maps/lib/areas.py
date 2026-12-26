"""The areas Maps' open data covers: what a source (fintraffic.py's chargers, digitraffic.py's traffic) says of where it holds, and what
traffic.py and chargesources.py work out from it. zone and cc (ISO 3166's, small) are for opening hours and the prices of the day."""
# Round the country and its waters, (lng, lat), some kilometres outside the border: a map beyond it says there is nothing to show
FINLAND = {"name": "Finland", "cc": "fi", "zone": "Europe/Helsinki", "outline": (
    (19.0, 60.6), (19.1, 59.9), (20.2, 59.4), (22.8, 59.55), (25.0, 59.8), (26.6, 59.95), (27.4, 60.15), (28.0, 60.5), (28.9, 60.95),
    (29.5, 61.25), (30.3, 61.75), (31.7, 62.8), (31.4, 63.2), (30.3, 63.75), (30.7, 64.2), (30.2, 64.75), (29.85, 65.0), (30.15, 65.6),
    (30.3, 65.8), (29.2, 66.85), (30.15, 67.7), (29.6, 68.05), (28.8, 68.25), (28.7, 68.8), (29.1, 68.95), (29.45, 69.5), (28.2, 70.15),
    (27.6, 70.15), (26.3, 70.0), (25.6, 69.5), (25.6, 69.0), (24.8, 68.7), (23.7, 68.9), (22.2, 69.05), (21.4, 69.4), (20.4, 69.1),
    (20.85, 68.85), (21.9, 68.45), (22.6, 68.3), (23.4, 67.95), (23.4, 67.45), (23.7, 66.8), (23.55, 66.3), (24.05, 65.8), (24.0, 65.4),
    (22.0, 64.2), (20.6, 63.4), (20.0, 62.5))}


def inside(lng, lat, outline):
    """Whether a point is within an area"""
    out = False
    for (ax, ay), (bx, by) in zip(outline, (*outline[1:], outline[0])):
        if (ay > lat) != (by > lat) and lng < ax + (bx - ax) * (lat - ay) / (by - ay):
            out = not out
    return out


def bounds(points):
    return [min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)]


def meet(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def covered(told):
    """The areas there are sources for, in words"""
    names = list(dict.fromkeys(s["area"]["name"] for s in told))
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
