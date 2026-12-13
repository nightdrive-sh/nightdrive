"""When a Nightdrive service keeps failing, one notification (#3313). A timer's service that fails shows nowhere but the
journal: Calendar's reminders failed every minute for four days before anyone saw (#3309). Each such unit has
`OnFailure=nightdrive-unit-failed@%n.service`, which runs `unit-failed UNIT` after every failure; this decides whether
it is worth a notification.

- A failure counts toward a streak; a successful run after the streak's last failure ends it, so only failures in a row
  count. For a Type=oneshot unit (a timer's) that is the journal's "Finished"; a long-running one (Type=simple, with
  Restart=on-failure) logs the same message, "Started", at every start, restarts included, so for it a success is a
  clean stop ("Stopped") or a run that stayed up for STAY_UP before it failed (#4745).
- FAILS in a row before the notification, then at most one per unit per QUIET: a unit failing every minute gets one a
  day, not one a minute.
- A unit that waits for the network (After=network-online.target: the syncs) doesn't count a failure while this computer
  is offline, and its streak must also have lasted NETWORK_AGE: a sync on a train or a server's short outage stays quiet.

The state is a small JSON file: {unit: {count, since, last, notified}}, times in Unix seconds.
"""

import contextlib
import fcntl
import json
import os
import subprocess
import time

FAILS = 3                    # failures in a row before the notification
NETWORK_AGE = 2 * 3600       # and, for a unit that needs the network, the streak's age
QUIET = 24 * 3600            # at most one notification per unit per this
# A unit whose state has a page in the launcher: its notification opens that (the level's name)
PAGES = {"nightdrive-backup.service": "backup"}
FORGET = 7 * 24 * 3600       # a unit that hasn't failed for this long is dropped from the state
# The user manager's "Finished UNIT" (job done) message: a successful run (sd-messages.h SD_MESSAGE_UNIT_STARTED)
FINISHED = "39f53479d3a045ac8e11786248231fbf"
JOURNAL = ["journalctl", "--user", "--no-pager", "-o", "json"]
# The user manager's "Starting UNIT" and "Started UNIT": a run's start (SD_MESSAGE_UNIT_STARTING, FINISHED)
RUN_START = {"7d4958e842da4a758f6c1cdc7b36dcc5", FINISHED}
# "Stopped UNIT" (SD_MESSAGE_UNIT_STOPPED): a stop job done. Clean unless "Failed with result" (SD_MESSAGE_UNIT_FAILURE_
# RESULT) came just before it: a unit that fails as it is stopped (killed at logout) logs both. Restart=on-failure's own
# restart logs no "Stopped" (failure, "Scheduled restart job", "Started"), and the user manager here doesn't log
# "Deactivated successfully" at all
STOPPED_OK = "9d1aaa27d60140bd96365438aad20286"
FAILED = "d9b373ed55a64feb8242e02dbe79a49c"
STAY_UP = 10 * 60            # a long-running unit up this long before it failed had worked: a new streak
RUN_BACK = 30                # Logs opens at most this long before the failed run's last line
BURST_GAP = 0.5              # a pause between two of its lines this long ends the error's burst


def state_path():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "nightdrive", "unit-failed.json")


def load(path=None):
    try:
        with open(path or state_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(state, path=None):
    path = path or state_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


@contextlib.contextmanager
def locked(path=None):
    """Two units failing at once each run a handler: one at a time reads and writes the state."""
    path = path or state_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def record(entry, now, last_ok, counted):
    """The unit's entry after a failure at `now`. last_ok: its newest successful run (None: not known). counted: False
    for a network unit while offline, which neither counts nor starts a streak."""
    e = dict(entry or {})
    if e.get("last") and last_ok and last_ok > e["last"]:
        e.pop("count", None), e.pop("since", None)     # it worked in between: a new streak
    if counted:
        e["count"] = e.get("count", 0) + 1
        e.setdefault("since", now)
        e["last"] = now
    return e


def due(entry, now, network):
    """Whether this failure gets the notification."""
    if entry.get("count", 0) < FAILS:
        return False
    if network and now - entry.get("since", now) < NETWORK_AGE:
        return False
    return "notified" not in entry or now - entry["notified"] >= QUIET


def prune(state, now):
    return {u: e for u, e in state.items()
            if now - max(e.get("last", 0), e.get("notified", 0)) < FORGET}


def _run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _entries(text):
    out = []
    for line in text.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def oneshot(unit):
    """Whether the unit's "Finished" means a run done well. Unknown (systemctl can't say): taken as one, as before."""
    return show(unit, "Type") in ("oneshot", "")


def _ts(e):
    try:
        return int(e["__REALTIME_TIMESTAMP"]) / 1e6
    except (KeyError, ValueError, TypeError):
        return None


def last_success(unit, now=None, is_oneshot=None):
    """When the unit last ran well, from the journal (Unix seconds), or None. A oneshot's newest "Finished"; for a
    long-running unit its newest clean stop, or the start of the run that just failed if it stayed up STAY_UP."""
    if (oneshot(unit) if is_oneshot is None else is_oneshot):
        for e in _entries(_run(JOURNAL + ["-u", unit, "MESSAGE_ID=" + FINISHED, "-n", "1", "-r"])):
            if _ts(e) is not None:
                return _ts(e)
        return None
    now = time.time() if now is None else now
    found = [(e.get("MESSAGE_ID"), _ts(e)) for e in _entries(_run(JOURNAL + [
        "-u", unit, "MESSAGE_ID=" + FINISHED, "MESSAGE_ID=" + STOPPED_OK, "MESSAGE_ID=" + FAILED, "-n", "20", "-r"]))]
    return long_running_success([(mid, ts) for mid, ts in found if ts is not None], now)


def long_running_success(found, now):
    """last_success for a long-running unit from its (message id, time) entries, newest first. What is newer than the
    newest failure (the one being handled) is already the restart's; from there back to the failure before: a clean
    stop, or a start that stayed up STAY_UP before the failure."""
    first = next((i for i, (mid, _) in enumerate(found) if mid == FAILED), None)
    failed_at = found[first][1] if first is not None else now
    rest = found[first + 1:] if first is not None else found
    best, first_start = None, True
    for i, (mid, ts) in enumerate(rest):
        if mid == FAILED:
            break                                       # the failure before: what is older was before it
        if mid == STOPPED_OK and (i + 1 >= len(rest) or rest[i + 1][0] != FAILED):
            return max(best or 0, ts)
        if mid == FINISHED and first_start:             # the failed run's own start (older ones: earlier runs')
            first_start = False
            if failed_at - ts >= STAY_UP:
                best = ts
    return best


def last_run(unit, now=None):
    """(error, at) of the run that just failed: its own last line of output (a Python error's last line, say), not
    systemd's lines about it, and where Logs opens (#4426, Unix seconds): the first line of the error's burst, the
    lines written with no pause of BURST_GAP between them, as a stack trace comes all at once. Not the last line: a
    trace is folded into its first line's row, so opening there would pass it. Never before the run's start, nor more
    than RUN_BACK before its last line (a chatty service). With no own line, `now` less RUN_BACK."""
    error, at, newest = "", None, None
    for e in _entries(_run(JOURNAL + ["-u", unit, "-n", "40", "-r"])):
        msg = e.get("MESSAGE")
        if e.get("MESSAGE_ID") in RUN_START:
            break                                       # the run's start: what is older is an earlier run's
        if e.get("MESSAGE_ID") or e.get("SYSLOG_IDENTIFIER") == "systemd" or not isinstance(msg, str):
            continue
        try:
            ts = int(e["__REALTIME_TIMESTAMP"]) / 1e6
        except (KeyError, ValueError):
            ts = None
        if not msg.strip():
            continue
        if not error:
            error, newest = msg.strip()[:200], ts
        if ts is not None and newest is not None and (newest - ts > RUN_BACK or (at or ts) - ts > BURST_GAP):
            break
        at = ts if ts is not None else at
    if at is None:
        at = (now if now is not None else time.time()) - RUN_BACK
    return error, at


def last_error(unit):
    return last_run(unit)[0]


def iso(ts):
    """ts as Logs' entries give their time (entry.iso): local, with its offset, to the millisecond."""
    import datetime
    return datetime.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="milliseconds")


def show(unit, prop):
    return _run(["systemctl", "--user", "show", "-p", prop, "--value", unit]).strip()


def needs_network(unit):
    return "network-online.target" in show(unit, "After").split()


def online():
    """NetworkManager's connectivity; without it (or when it can't tell: checking off), an IPv4 default route."""
    state = _run(["nmcli", "-t", "-f", "CONNECTIVITY", "general"]).strip()
    if state in ("full", "limited", "portal", "none"):
        return state == "full"
    try:
        with open("/proc/net/route") as f:
            return any(len(c) > 1 and c[1] == "00000000" for c in (line.split() for line in f))
    except OSError:
        return False


def when(ts, now):
    t, today = time.localtime(ts), time.localtime(now)
    return time.strftime("%H:%M" if t[:3] == today[:3] else "%-d.%-m. %H:%M", t)


def message(unit, entry, now, description, error):
    """(summary, body) of the notification."""
    name = description or unit
    body = f"Failed {entry['count']} times in a row since {when(entry['since'], now)}."
    if error:
        body += f"\n{error}"
    body += f"\nThe log: journalctl --user -u {unit}"
    return f"{name} keeps failing", body


def recover(unit, ts, path=None, clean=False, is_oneshot=oneshot):
    """UNIT ran well at ts (the journal's job-done message, seen by the signal bus's journal sensor, #3773): its streak
    ends here rather than at its next failure, so `unit-failed list` and unit.recovered tell it at once. Returns the
    streak's length, or 0 when it had none (or failed again after ts). clean: a clean stop ("Stopped"), a
    success for any unit; otherwise the "Finished"/"Started" message, a success only for a oneshot."""
    with locked(path):
        state = load(path)
        e = state.get(unit)
        if not e or not e.get("count") or e.get("last", 0) > ts:
            return 0
        if not clean and not is_oneshot(unit):      # asked only for a unit with a streak: rare
            return 0
        n = e.pop("count")
        e.pop("since", None)
        save(state, path)
        return n
