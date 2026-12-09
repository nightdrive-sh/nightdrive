"""Sunrise and sunset on the signal bus (Dashboard #3774): devices.py ticks it once a minute.

  sun.rise {at, zone}    at: the time it rose, HH:MM local; zone: the time zone the place is estimated from
  sun.set {at, zone}

Nightdrive knows no location of its own, so the place is the time zone's city, from zone1970.tab's coordinates
(Europe/Helsinki → Helsinki): in a wide zone the sun may rise many minutes from what the sky does (Oulu's winter
sunrise is an hour after Helsinki's). A zone with no coordinates (UTC, Etc/…) sends nothing; nor do days the sun
doesn't rise or set (a polar winter or summer).

Times come from the sunrise equation (NOAA's, within a minute or two of an almanac). The tick reads the wall clock, so a
sleep doesn't shift it as a monotonic timer would; an event missed by more than LATE_S (the computer was asleep or
off) isn't sent late, as "the sun set" two hours on would trigger a rule at the wrong time. A zone change calls
time.tzset() (#4687): a running Python keeps the zone it started in, and `at` and the day would stay the old zone's.
What was sent is kept in a file beside the bus's sockets (SENT_FILE, in the runtime dir: gone at logout and boot), so a
sensor that restarts within LATE_S of a sunset doesn't send it twice (#4690).
"""
import datetime
import json
import math
import os
import time

ZONES = "/usr/share/zoneinfo/zone1970.tab"
LATE_S = 600          # s past the moment an event may still be sent (the tick's minute and a slow wake)
SENT_FILE = "sun-sent.json"
ALTITUDE = -0.833     # degrees: the sun's centre at sunrise, refraction and its radius counted


def coords(zone, tab=ZONES):
    """(lat, lon) in degrees of the zone's city, or None."""
    try:
        with open(tab) as f:
            for line in f:
                if line.startswith("#"):
                    continue
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 3 and parts[2] == zone:
                    return iso6709(parts[1])
    except OSError:
        pass
    return None


def iso6709(s):
    """'+6010+02458' or '+404251-0740023' → (60.17, 24.97)."""
    i = max(s.rfind("+"), s.rfind("-"))
    lat, lon = s[:i], s[i:]

    def deg(v, width):
        sign = -1 if v[0] == "-" else 1
        d = v[1:]
        whole, rest = int(d[:width]), d[width:]
        mins = int(rest[:2]) if rest else 0
        secs = int(rest[2:4]) if len(rest) > 2 else 0
        return sign * (whole + mins / 60 + secs / 3600)
    return deg(lat, 2), deg(lon, 3)


def sun_times(day, lat, lon):
    """(rise, set) as Unix times for the date `day` (a datetime.date) at lat, lon; None for either the sun doesn't do."""
    noon = datetime.datetime(day.year, day.month, day.day, 12, tzinfo=datetime.timezone.utc).timestamp()
    n = round(noon / 86400 + 2440587.5 - 2451545.0)      # the day number of that date
    j = n + 0.0008 - lon / 360                          # 0.0008: the leap seconds since 2000
    m = (357.5291 + 0.98560028 * j) % 360
    mr = math.radians(m)
    c = 1.9148 * math.sin(mr) + 0.02 * math.sin(2 * mr) + 0.0003 * math.sin(3 * mr)
    lam = math.radians((m + c + 180 + 102.9372) % 360)
    transit = 2451545.0 + j + 0.0053 * math.sin(mr) - 0.0069 * math.sin(2 * lam)
    dec = math.asin(math.sin(lam) * math.sin(math.radians(23.4397)))
    phi = math.radians(lat)
    cos_w = (math.sin(math.radians(ALTITUDE)) - math.sin(phi) * math.sin(dec)) / (math.cos(phi) * math.cos(dec))
    if not -1 <= cos_w <= 1:
        return None, None
    w = math.degrees(math.acos(cos_w)) / 360
    unix = lambda jd: (jd - 2440587.5) * 86400  # noqa: E731
    return unix(transit - w), unix(transit + w)


class Sun:
    """send(topic, data, kind) sends; zone() is the time zone now (devices.py's time.zone)."""

    def __init__(self, send, zone, tab=ZONES, path=None):
        self.send, self.zone, self.tab = send, zone, tab
        self.path = path          # where sent is kept across a restart; None: only in memory (the tests')
        self.sent = self.load()   # (topic, unix time) already told, so a minute's ticks tell each once
        self.place = (None, None)  # (zone, its coordinates): the table is read again only when the zone changes

    def load(self):
        try:
            with open(self.path) as f:
                return {(t, at) for t, at in json.load(f) if isinstance(t, str) and isinstance(at, int)}
        except (OSError, TypeError, ValueError):     # none yet, or a broken one: at worst one sent again
            return set()

    def save(self):
        if self.path is None:
            return
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(sorted(self.sent), f)
            os.replace(tmp, self.path)
        except OSError as e:
            print(f"devices: {SENT_FILE} not saved ({e.strerror or e})", flush=True)

    def events(self, now):
        """[(topic, unix time)] around now: yesterday's, today's and tomorrow's, in the zone's place."""
        z = self.zone()
        if self.place[0] != z:
            if self.place[0] is not None:
                time.tzset()          # /etc/localtime changed: local times from now on are the new zone's
            self.place = (z, coords(z, self.tab) if z else None)
        where = self.place[1]
        if where is None:
            return []
        today = datetime.datetime.fromtimestamp(now).date()
        out = []
        for d in (today - datetime.timedelta(days=1), today, today + datetime.timedelta(days=1)):
            rise, set_ = sun_times(d, *where)
            out += [(t, at) for t, at in (("sun.rise", rise), ("sun.set", set_)) if at is not None]
        return out

    def tick(self, now):
        z = self.zone()
        for topic, at in self.events(now):
            if at <= now < at + LATE_S and (topic, round(at)) not in self.sent:
                self.sent.add((topic, round(at)))
                self.save()
                hhmm = datetime.datetime.fromtimestamp(at).strftime("%H:%M")
                self.send(topic, {"at": hhmm, "zone": z})
        self.sent = {s for s in self.sent if s[1] > now - 2 * 86400}
