"""What an entity was before now (#5547): Claude's home_assistant_history, "how much electricity went yesterday", "when
was the door opened".

    home-assistant history ID [--from WHEN] [--to WHEN] [--period 5minute|hour|day|week|month]

Without --period, its changes from Home Assistant's history (the REST API's /api/history), which its recorder keeps
some days (10 unless set otherwise):
    {id, name, unit?, from, to, time_zone, was, changes: [{at, state}], left_out?}
was is its state at from; a binary sensor's on and off in words (a door's open and closed). At most MAX changes, the
latest: left_out is how many earlier ones there were.

With --period, its long-term statistics a period at a time (the WebSocket's recorder/statistics_during_period), which
Home Assistant keeps for good (5minute's short-term ones about 10 days), of a sensor with a state_class only:
    {id, name, unit?, period, from, to, time_zone, rows: [{start, change?, mean?, min?, max?}], total?, left_out?}
change is what a counting sensor (kWh, m³) went up in the period, total their sum over the whole span; mean, min and
max a measurement's (a temperature). At most MAX_ROWS rows, the latest. The statistics are made an hour at a time, so
the hour under way isn't in them yet.

WHEN: today, yesterday, a date (2026-12-19) or a date and a time (2026-12-19 18:30, or with T), in Home Assistant's
time zone unless it has an offset. A date as --to is the end of that day, so --from yesterday --to yesterday is all of
yesterday. Without --to, now; without --from, a span back from --to (DEFAULT_SPAN). Every time out is in that zone.

Claude's calls (NIGHTDRIVE_MCP=1) keep to Access as states does: without the presence choice no history of what says
whether anyone is home or where a phone is (a person, a phone tracker, a zone, a presence sensor).
"""
import datetime
import json
import re
import urllib.error
import urllib.parse
import zoneinfo

import reach
import ws
from claude_access import THEIRS, WHERE, allowed
from client import Client, die
from words import said

ENTITY = re.compile(r"[a-z_]+\.[a-z0-9_]+")
PERIODS = ("5minute", "hour", "day", "week", "month")
MAX = 200                 # changes out; a power meter's day has thousands
MAX_ROWS = 400            # statistics' rows out
DAY = datetime.timedelta(days=1)
# How far back without --from: a day of changes, or a handful of periods
DEFAULT_SPAN = {None: DAY, "5minute": datetime.timedelta(hours=2), "hour": DAY, "day": 7 * DAY, "week": 56 * DAY,
                "month": 365 * DAY}
WS_TIMEOUT = 15           # s for the statistics' answer
# An alarm panel's past says when the house was left empty (armed_away) and when someone came back, whatever its
# name: hidden without the presence choice, as Home's own tools hide it (plugins/home/lib/claude.py's ARMED)
ARMED = "alarm_control_panel"


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def zone(name):
    try:
        return zoneinfo.ZoneInfo(name)
    except (TypeError, ValueError, OSError, zoneinfo.ZoneInfoNotFoundError):
        return datetime.timezone.utc


def when(text, tz, end=False):
    """--from or --to as an aware datetime; a date alone is its midnight, or the next one as --to"""
    t = text.strip().lower()
    today = now().astimezone(tz).date()
    day = {"today": today, "yesterday": today - DAY}.get(t)
    if day is None and re.fullmatch(r"\d{4}-\d\d-\d\d", t):
        day = datetime.date.fromisoformat(t)
    if day is not None:
        start = datetime.datetime.combine(day + (DAY if end else datetime.timedelta()), datetime.time(), tz)
        return start
    try:
        at = datetime.datetime.fromisoformat(text.strip().replace(" ", "T", 1))
    except ValueError:
        die(f"{text!r} isn't a time: today, yesterday, 2026-12-19 or 2026-12-19 18:30", 2)
    return at if at.tzinfo else at.replace(tzinfo=tz)


def floor(at, period):
    """A period's start: statistics come a whole period at a time, from its start"""
    if period in ("day", "week", "month"):
        at = at.replace(hour=0, minute=0, second=0, microsecond=0)
        if period == "week":
            at -= at.weekday() * DAY
        elif period == "month":
            at = at.replace(day=1)
    elif period == "hour":
        at = at.replace(minute=0, second=0, microsecond=0)
    return at


def shown(at, tz, date_only=False):
    at = at.astimezone(tz)
    return at.strftime("%Y-%m-%d" if date_only else "%Y-%m-%d %H:%M" if not at.second else "%Y-%m-%d %H:%M:%S")


def parse_at(value):
    """A time Home Assistant gave: ISO text, or ms or s since the epoch (the statistics' start)"""
    if isinstance(value, (int, float)):
        return datetime.datetime.fromtimestamp(value / 1000 if value > 1e11 else value, datetime.timezone.utc)
    return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def number(v):
    return round(v, 3) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def entity(c, eid):
    """Its state now, for its name, unit and whether it says where people are"""
    try:
        return c.call("GET", "/api/states/" + eid)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            e.close()
            die(f"Home Assistant has no {eid}: home_assistant_states (with sensors and a search) lists them")
        raise


def changes(c, eid, attrs, start, end, tz):
    q = urllib.parse.urlencode({"filter_entity_id": eid, "end_time": end.isoformat(),
                                "significant_changes_only": "0"})
    got = c.call("GET", f"/api/history/period/{urllib.parse.quote(start.isoformat(), safe='')}?{q}"
                        "&minimal_response&no_attributes")
    rows = got[0] if isinstance(got, list) and got and isinstance(got[0], list) else []
    domain = eid.partition(".")[0]
    out, last, was = [], None, None
    for r in rows:
        st = r.get("state") if isinstance(r, dict) else None
        if st is None or st == last:     # an attribute's change, not the state's
            continue
        last = st
        at = parse_at(r.get("last_changed") or r.get("last_updated") or start.isoformat())
        if not out and was is None and at <= start + datetime.timedelta(seconds=1):
            was = said(domain, attrs, st)     # the state it had at start, which Home Assistant gives first
            continue
        out.append({"at": shown(at, tz), "state": said(domain, attrs, st)})
    result = {"was": was}
    if len(out) > MAX:
        result["left_out"] = len(out) - MAX
        out = out[-MAX:]
    result["changes"] = out
    return result


def connect(c):
    """The WebSocket at the address the REST calls use (network.py's rules), signed in with the token"""
    base, host = c.pick()
    conn = ws.Conn.open(base, host)
    try:
        conn.settimeout(WS_TIMEOUT)
        if conn.recv().get("type") != "auth_required":
            raise ws.Closed("not Home Assistant's WebSocket")
        conn.send({"type": "auth", "access_token": c.tok})
        got = conn.recv().get("type")
        if got == "auth_invalid":
            die("Home Assistant refused the token: make a new one in HA › Profile › Security")
        if got != "auth_ok":
            raise ws.Closed(f"auth: {got}")
    except BaseException:
        conn.close()
        raise
    return conn


def statistics(c, eid, start, end, period, tz):
    msg = {"id": 1, "type": "recorder/statistics_during_period", "start_time": start.isoformat(),
           "end_time": end.isoformat(), "statistic_ids": [eid], "period": period,
           "types": ["change", "mean", "min", "max"]}
    try:
        conn = connect(c)
        try:
            conn.send(msg)
            while True:
                got = conn.recv()
                if got.get("id") == 1 and got.get("type") == "result":
                    break
        finally:
            conn.close()
    except (ws.Closed, OSError, ValueError) as e:
        die(f"Home Assistant's statistics didn't come: {e}")
    if not got.get("success"):
        die("Home Assistant: " + str((got.get("error") or {}).get("message", "no statistics")))
    rows = (got.get("result") or {}).get(eid) or []
    if not rows:
        return None
    out = []
    for r in rows:
        row = {"start": shown(parse_at(r.get("start")), tz, period in ("day", "week", "month"))}
        row.update({k: number(r.get(k)) for k in ("change", "mean", "min", "max") if number(r.get(k)) is not None})
        out.append(row)
    result = {}
    if any("change" in r for r in out):
        result["total"] = number(sum(r.get("change", 0) for r in out))      # of them all, the rows left out too
    if len(out) > MAX_ROWS:
        result["left_out"] = len(out) - MAX_ROWS
        out = out[-MAX_ROWS:]
    result["rows"] = out
    return result


def history(c, eid, start_text=None, end_text=None, period=None):
    now_state = entity(c, eid)
    attrs = now_state.get("attributes") or {}
    if not allowed("presence") and (reach.hidden(eid, attrs) or eid.partition(".")[0] == ARMED):
        die(f"No history of {eid}: it says whether anyone is home or where they are, which {WHERE} keeps from Claude. "
            + THEIRS)
    tz = zone((c.call("GET", "/api/config") or {}).get("time_zone"))
    end = when(end_text, tz, end=True) if end_text else now()
    start = when(start_text, tz) if start_text else end - DEFAULT_SPAN[period]
    if period:
        start = floor(start.astimezone(tz), period)
    if start >= end:
        die(f"--from ({shown(start, tz)}) isn't before --to ({shown(end, tz)})", 2)
    out = {"id": eid, "name": attrs.get("friendly_name") or eid}
    if attrs.get("unit_of_measurement"):
        out["unit"] = attrs["unit_of_measurement"]
    if period:
        out["period"] = period
    out.update({"from": shown(start, tz), "to": shown(end, tz), "time_zone": str(tz)})
    if period:
        got = statistics(c, eid, start, end, period, tz)
        if got is None:
            die(f"Home Assistant has no statistics of {eid} then: only a sensor with a state_class has them (a "
                "meter, a temperature), and 5minute's only for about 10 days. Leave period out for its changes.")
        out.update(got)
    else:
        out.update(changes(c, eid, attrs, start, end, tz))
    print(json.dumps(out, ensure_ascii=False))


def main(a):
    """bin/home-assistant's history: a is [history, ID, options…]; False when it isn't one this takes"""
    if len(a) < 2 or not ENTITY.fullmatch(a[1]):
        return False
    opts, rest = {}, a[2:]
    while rest:
        if len(rest) < 2 or rest[0] not in ("--from", "--to", "--period") or rest[0] in opts:
            return False
        opts[rest[0]], rest = rest[1], rest[2:]
    period = opts.get("--period")
    if period is not None and period not in PERIODS:
        die(f"--period is one of {', '.join(PERIODS)}", 2)
    history(Client(), a[1], opts.get("--from"), opts.get("--to"), period)
    return True
