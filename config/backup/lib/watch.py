"""`nightdrive backup watch`: a warning when the last backup is STALE_DAYS old, whatever the timer does (#4828).

The run's own failure notice (OnFailure, unit_failed.py) comes only from a run: with nightdrive-backup.timer off, or
never firing, nothing ran and nothing told. This runs instead on day.first_unlock (the backup.stale entry's sent_on in
config/signals/system.json): the session's start or the first unlock of the day, so after a wake too. It sends
backup.stale, whose default rule is the notification, when
- backup is set up and stale (cli.stale: no good backup in STALE_DAYS),
- it hasn't sent one in AGAIN_HOURS (a day), or WEEK_HOURS when the person turned the timer off themselves
  (`timer off`, `setup --no-timer`): they back up by hand, and a weekly reminder is enough,
- and the run's own notice hasn't come in that day: with the timer running, a stale run fails and unit-failed tells.
The notification says when the timer isn't running, with a button to turn it on.
"""
import json
import os
import subprocess
import time

import backup_signal
import cli
import conf

AGAIN_HOURS = 20        # once a day, a little early so a morning's unlock isn't skipped for an evening's
WEEK_HOURS = 7 * 24     # the timer turned off by the person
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
    """Whether the hourly timer is running: True, False, or None when systemctl can't say."""
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", cli.TIMER], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    state = r.stdout.strip()
    return True if state in ("active", "activating", "reloading") else False if state else None


def unit_failed_notified(now):
    """When unit-failed last told of the backup run failing (Unix seconds), or None (its state: unit_failed.py)."""
    path = conf.STATE_DIR.parent / "unit-failed.json"
    try:
        entry = json.loads(path.read_text()).get(UNIT) or {}
    except (OSError, ValueError, AttributeError):
        return None
    t = entry.get("notified")
    return t if isinstance(t, (int, float)) and t <= now else None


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
    by_user = conf.timer_off() and active is not True     # turned on again with systemctl: no longer off
    last = read_state().get("notified")
    if isinstance(last, (int, float)) and now - last < (WEEK_HOURS if by_user else AGAIN_HOURS) * 3600:
        return None, "told already"
    told = unit_failed_notified(now)
    if active and told is not None and now - told < AGAIN_HOURS * 3600:
        return None, "the run's own notice told"
    summary, body = message(st, active, by_user, now)
    return {"summary": summary, "message": body, "last_ok": st.get("last_ok") or "",
            "timer": "off by you" if by_user else {True: "on", False: "stopped", None: "unknown"}[active],
            "timer_stopped": active is False or by_user}, None


def run(now=None):
    """Sends backup.stale when it is due. Returns (data sent or None, why not)."""
    now = time.time() if now is None else now
    data, why = check(now)
    if data:
        conf.write_atomic(state_path(), json.dumps({"notified": now}) + "\n")
        backup_signal.emit(TOPIC, data, or_notify=True)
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
