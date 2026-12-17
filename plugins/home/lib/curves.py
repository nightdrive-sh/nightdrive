"""A sensor's last 24 hours for its small curve (#5068): `nighthome history ID…` → {id: [value or null, …]}, POINTS of
them from the oldest to now, each the time-weighted average of its stretch. A binary sensor's are 0–1, how much of the
stretch it was on."""
import datetime
import urllib.parse

import ha
import things

HOURS, POINTS = 24, 96        # a point a quarter of an hour


def value(state):
    return 1.0 if state == "on" else 0.0 if state == "off" else things.number(state)


def moment(text):
    try:
        return datetime.datetime.fromisoformat(text).timestamp()
    except (TypeError, ValueError):
        return None


def averaged(changes, start, end, points=POINTS):
    """changes: [(time, value or None)], each holding until the next. None for a stretch nothing was known in"""
    width = (end - start) / points
    total, known = [0.0] * points, [0.0] * points
    changes = sorted(changes, key=lambda ch: ch[0])
    for i, (at, v) in enumerate(changes):
        until = min(end, changes[i + 1][0] if i + 1 < len(changes) else end)
        at = max(start, at)
        if v is None or until <= at:
            continue
        for p in range(int((at - start) / width), min(points - 1, int((until - start) / width)) + 1):
            held = min(until, start + (p + 1) * width) - max(at, start + p * width)
            if held > 0:
                total[p] += v * held
                known[p] += held
    return [round(t / k, 3) if k else None for t, k in zip(total, known)]


def last_day(c, ids, now=None):
    if not ids:
        return {}
    end = now or datetime.datetime.now(datetime.timezone.utc)
    start = end - datetime.timedelta(hours=HOURS)
    query = urllib.parse.urlencode({"filter_entity_id": ",".join(ids), "end_time": end.isoformat(),
                                    "minimal_response": "", "no_attributes": "", "significant_changes_only": "0"})
    got = ha.call(c, "GET", f"/api/history/period/{urllib.parse.quote(start.isoformat())}?{query}")
    out = {}
    for rows in got if isinstance(got, list) else []:
        # Only an entity's first row names it (minimal_response)
        eid = rows[0].get("entity_id") if rows and isinstance(rows[0], dict) else None
        if eid not in ids:
            continue
        changes = [(moment(r.get("last_changed") or r.get("last_updated")), value(r.get("state"))) for r in rows
                   if isinstance(r, dict)]
        points = averaged([ch for ch in changes if ch[0] is not None], start.timestamp(), end.timestamp())
        if any(p is not None for p in points):
            out[eid] = points
    return out
