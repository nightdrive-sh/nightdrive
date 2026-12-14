"""A counting sensor's last days for its bars (#5130): `nighthome days ID…`, from Home Assistant's own long-term
statistics, so nothing is counted or kept here. A sensor that counts up has those when its state_class is total or
total_increasing (kWh, m³, litres), and an ordinary user's token may read them.

  {"until": ms, "dates": ["2026-12-08", …], "sensors": {id: {"days": [change or null, …], "last", "reset"}}}

dates: DAYS of them, today last, as days begin where Home Assistant is. until: when today ends. A day Home Assistant has
nothing of is null, not 0. A sensor without statistics isn't among them.

The statistics are an hour's at a time, so today's lacks the hour under way: last is the sensor's own reading where they
end (and reset its last_reset then, ms), and the window adds what it has counted since (app/Blocks.js, today).
"""
import datetime
import zoneinfo

import ha
import things
import watch
import ws

DAYS = 7
ASKED = 20            # ids in one question


def zone(name):
    try:
        return zoneinfo.ZoneInfo(name)
    except (TypeError, ValueError, OSError, zoneinfo.ZoneInfoNotFoundError):
        return None                   # this computer's


def midnight(day, tz):
    return datetime.datetime.combine(day, datetime.time(), tz).astimezone(tz)


def date_of(ms, tz):
    return datetime.datetime.fromtimestamp(ms / 1000, tz).date()


def ask(conn, mid, msg):
    """One question on the WebSocket and its result; Unreachable when Home Assistant refuses it"""
    conn.send({"id": mid, **msg})
    while True:
        got = conn.recv()
        if got.get("id") == mid and got.get("type") == "result":
            if not got.get("success"):
                raise ha.Unreachable("Home Assistant: " + str((got.get("error") or {}).get("message", "no statistics")))
            return got.get("result")


def summed(c):
    """The ids Home Assistant keeps sums of, as the watch asks them; None when it doesn't say"""
    try:
        conn = watch.connect(c)
        try:
            conn.settimeout(15)
            return {i["statistic_id"] for i in ask(conn, 1, {"type": "recorder/list_statistic_ids", "statistic_type": "sum"}) or []}
        finally:
            conn.close()
    except (ha.Unreachable, ws.Closed, OSError, ValueError):
        return None


def sensor(rows, dates, tz):
    """One sensor's rows, a day each ({start, change, state, last_reset}, only those there are), put on the days"""
    by_day, last, reset = {}, None, None
    for r in rows:
        day, change = date_of(r["start"], tz), things.number(r.get("change"))
        if change is not None:
            by_day[day] = round(change, 6)
        if things.number(r.get("state")) is not None:
            last, reset = things.number(r["state"]), things.number(r.get("last_reset"))
    return {"days": [by_day.get(d) for d in dates], "last": last, "reset": reset}


def last_days(ids, now=None, connect=watch.connect):
    if not ids:
        return {"until": 0, "dates": [], "sensors": {}}
    try:
        conn = connect()
        try:
            conn.settimeout(15)
            tz = zone((ask(conn, 1, {"type": "get_config"}) or {}).get("time_zone"))
            today = (now or datetime.datetime.now(datetime.timezone.utc)).astimezone(tz).date()
            dates = [today - datetime.timedelta(days=n) for n in range(DAYS - 1, -1, -1)]
            rows = {}
            for at in range(0, len(ids), ASKED):
                rows.update(ask(conn, 2 + at, {
                    "type": "recorder/statistics_during_period", "start_time": midnight(dates[0], tz).isoformat(),
                    "statistic_ids": ids[at:at + ASKED], "period": "day", "types": ["change", "state", "last_reset"]}) or {})
        finally:
            conn.close()
    except (ws.Closed, OSError, ValueError) as e:
        raise ha.Unreachable(f"Home Assistant: {e}")
    return {"until": round(midnight(today + datetime.timedelta(days=1), tz).timestamp() * 1000),
            "dates": [d.isoformat() for d in dates],
            "sensors": {i: sensor(rows[i], dates, tz) for i in ids
                        if any(r.get("change") is not None for r in rows.get(i) or [])}}     # a temperature's say nothing
