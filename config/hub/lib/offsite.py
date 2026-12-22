"""The Hub's copy off its own machine, as its Info tells it (`install-server.sh --offsite`, the Hub's protocol.md › Info):
nobody looks at that machine, so the computers that sync say when the copy no longer goes (#3517)."""
import datetime
import time

# As `nightdrive backup`: a night or two missed is no alarm, the third is
LATE_HOURS = 72


def hours_since(stamp, now=None):
    """Hours since a time the Hub gave (2026-12-23T04:02:11+0200), None for none or one that isn't a time."""
    try:
        then = datetime.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z")
    except (TypeError, ValueError):
        return None
    return ((now or time.time()) - then.timestamp()) / 3600


def read(info):
    """{"last_ok", "failed", "late"} from the Hub's Info, None where it has no copy off its machine. late: none has
    gone in LATE_HOURS, counted from when it was set up before the first."""
    d = info.get("offsite")
    if not isinstance(d, dict):
        return None
    hours, failed = hours_since(d.get("last_ok")), bool(d.get("failed"))
    return {"last_ok": d["last_ok"] if hours is not None else None, "failed": failed,
            "late": (hours_since(d.get("since")) or 0 if hours is None else hours) >= LATE_HOURS}


def line(d):
    """The status's words: "2026-12-23T04:02:11+0200 (the last try failed: …)"."""
    said = d["last_ok"] or "none yet"
    if d["failed"]:
        return said + " (the last try failed; on the Hub's machine: systemctl --user status nightdrive-hub-offsite)"
    return said + (" (late: is the Hub's nightly run on? systemctl --user list-timers there)" if d["late"] else "")
