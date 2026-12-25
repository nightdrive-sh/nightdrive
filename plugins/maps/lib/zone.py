"""The time zone of a place, for whether it is open now. Neither service tells it, so it is the nearest of its country's
zone cities (the system's zone.tab), and none where another zone's city is about as near: no answer rather than an hour
wrong."""
import math
import re
from datetime import datetime
from zoneinfo import ZoneInfo

TAB = "/usr/share/zoneinfo/zone.tab"
CLEAR = 3       # the nearest city with another time has to be this many times as far,
CLOSE, FAR = 0.6, 10    # and the nearest one in the same town (degrees) or that other one a long way off: Byron Bay is
                        # nearer to Brisbane, over the border, than to Sydney, whose time it keeps


def _degrees(text):
    sign, digits = -1 if text[0] == "-" else 1, text[1:]
    cut = len(digits) - (4 if len(digits) > 5 else 2)
    return sign * (int(digits[:cut]) + int(digits[cut:cut + 2]) / 60)


def cities(cc, tab=TAB):
    out = []
    try:
        with open(tab) as f:
            for row in f:
                got = re.match(r"([A-Z]{2})\t([+-]\d+)([+-]\d+)\t([^\t\n]+)", row)
                if got and got[1].lower() == cc:
                    out.append((got[4], _degrees(got[2]), _degrees(got[3])))
    except OSError:
        pass
    return out


def of(cc, lat, lng):
    """A ZoneInfo, or None when it can't be told."""
    def far(c):
        return math.hypot(c[1] - lat, ((c[2] - lng + 180) % 360 - 180) * math.cos(math.radians(lat)))
    try:
        near = [(far(c), ZoneInfo(c[0])) for c in sorted(cities(cc), key=far)]
    except (OSError, ValueError):       # no zone data
        return None
    if not near:
        return None
    time = datetime.now(near[0][1]).utcoffset()
    other = next((d for d, z in near if datetime.now(z).utcoffset() != time), None)
    sure = other is None or other >= CLEAR * near[0][0] and (near[0][0] <= CLOSE or other >= FAR)
    return near[0][1] if sure else None
