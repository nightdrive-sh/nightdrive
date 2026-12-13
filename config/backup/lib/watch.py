"""`nightdrive backup watch`: a warning when the last backup is STALE_DAYS old, whatever the timer does (#4828).

The run's own failure notice (OnFailure, unit_failed.py) comes only from a run: with nightdrive-backup.timer off, or
never firing, nothing ran and nothing told. This runs instead on day.first_unlock (the backup.stale entry's sent_on in
config/signals/system.json): the session's start or the first unlock of the day, so after a wake too. It sends
backup.stale, whose default rule is the notification, when
- backup is set up and stale (cli.stale: no good backup in STALE_DAYS),
- it hasn't sent one today (calendar days: the first unlock comes at a different hour each day), or in WEEK_DAYS when
  the person turned the timer off themselves (`timer off`, `setup --no-timer`): they back up by hand, and a weekly
  reminder is enough,
- and the timer isn't doing its work already: while it runs and fires, a stale run fails, and unit-failed's own notice
  tells, once a day. So a running timer that tried within TRIED_HOURS, or whose run failed within a day (a streak in
  unit-failed's state), is left to it: two notifications of one fault otherwise, one at the unlock and one at the
  next hourly run.
The notification says when the timer isn't running, with a button to turn it on.
"""
import json
import os
import subprocess
import datetime
import time

import backup_signal
import cli
import conf

WEEK_DAYS = 7           # the timer turned off by the person: a reminder a week
TRIED_HOURS = 2         # the hourly timer tried this recently: it fires
STREAK_HOURS = 24       # its run failed this recently: unit-failed tells of it (its QUIET)
UNIT = "nightdrive-backup.service"
TOPIC = "backup.stale"


def state_path():
    return conf.STATE_DIR / "watch.json"


def read_state():
    try:
        return json.loads(state_path().read_text())
    except (FileNotFoundError, ValueError):
        return {}


def timer_active():
    """Whether the hourly timer is running: True, False, or None when systemctl can't say (or isn't asked: the tests'
    NIGHTDRIVE_BACKUP_NO_TIMER, as in cli.timer)."""
    if os.environ.get("NIGHTDRIVE_BACKUP_NO_TIMER"):
        return None
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", cli.TIMER], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    state = r.stdout.strip()
    return True if state in ("active", "activating", "reloading") else False if state else None


def off_by_user(active):
    """The person turned the timer off, and hasn't turned it on again with systemctl."""
    return conf.timer_off() and active is not True


def timer_word(active):
    return "off by you" if off_by_user(active) else {True: "on", False: "stopped", None: "unknown"}[active]


def run_failing(now):
    """Whether the backup run is in a streak of failures, its last within STREAK_HOURS (unit_failed.py's state)."""
    path = conf.STATE_DIR.parent / "unit-failed.json"
    try:
        entry = json.loads(path.read_text()).get(UNIT) or {}
    except (OSError, ValueError, AttributeError):
        return False
    last = entry.get("last")
    return bool(entry.get("count")) and isinstance(last, (int, float)) and now - last < STREAK_HOURS * 3600


def days_between(then, now):
    """Calendar days from one Unix time to another, in local time."""
    return (datetime.date.fromtimestamp(now) - datetime.date.fromtimestamp(then)).days


def message(st, active, by_user, now):
    """(summary, body) of the notification."""
    hours = conf.age_hours(st.get("last_ok"), now)
    if hours is None:
        summary = "No backup yet"
        body = "Backup was set up on %s and nothing has gone through since." % (st.get("setup") or "?")[:10]
    else:
        summary = "No backup in %d days" % (hours // 24)
        body = "The last one was on %s." % st["last_ok"][:10]
    if by_user:
        body += " The daily backup is off, as you turned it off: back up now, or turn it on again."
    elif active is False:
        body += " The daily backup's timer isn't running."
    elif st.get("state") not in (None, "ok") and st.get("error"):
        body += " The last try (%s): %s" % ((st.get("last_try") or "?")[:16].replace("T", " "), st["error"])
    elif st.get("last_try"):
        body += " The last try was on %s." % st["last_try"][:16].replace("T", " ")
    return summary, body


def check(now=None):
    """What a watch does now: (data to send, or None, and why not). Doesn't send or write."""
    now = time.time() if now is None else now
    if not conf.load():
        return None, "not set up"
    st = conf.read_status()
    if not cli.stale(st):
        return None, "not stale"
    active = timer_active()
    by_user = off_by_user(active)
    last = read_state().get("notified")
    if isinstance(last, (int, float)) and days_between(last, now) < (WEEK_DAYS if by_user else 1):
        return None, "told already"
    tried = conf.age_hours(st.get("last_try"), now)
    if active and ((tried is not None and tried < TRIED_HOURS) or run_failing(now)):
        return None, "the timer's run tells"
    summary, body = message(st, active, by_user, now)
    return {"summary": summary, "message": body, "last_ok": st.get("last_ok") or "",
            "timer": timer_word(active),
            "timer_stopped": active is False or by_user}, None


def run(now=None):
    """Sends backup.stale when it is due. Returns (data sent or None, why not)."""
    now = time.time() if now is None else now
    data, why = check(now)
    if data:
        # Told only once it went: a bus that didn't answer tries again at the next unlock
        if not backup_signal.emit(TOPIC, data, or_notify=True):
            return None, "signals emit failed"
        conf.write_atomic(state_path(), json.dumps({"notified": now}) + "\n")
    return data, why


def main(as_json=False):
    data, why = run()
    if as_json:
        print(json.dumps({"sent": bool(data), **(data or {"why": why})}, indent=1))
    elif data:
        print("%s. %s" % (data["summary"], data["message"]))
    elif os.isatty(1):
        print("Nothing to warn of (%s)." % why)
    return 0
