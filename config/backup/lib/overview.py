"""`nightdrive backup status`: the whole state of the backup, for Settings › Backup, the top bar's mark and Claude's
backup_status (#1615). Everything is read from this computer (status.json, running.json, kept.py's files, systemd):
it never asks the repository, so it answers at once and away from the network.

"problem" is what there is to say, in words, and what to do about it; null when all is well:
    {"kind", "alert", "text", "advice"}
- failed   the last try gave an error, or backup.conf can't be read
- stale    no backup in cli.STALE_DAYS
- waiting  out of reach for less than that, the keyring locked, or the timer turned off by the person themselves
alert is true for the first two: only those put the mark in the top bar (topbar/scripts/status).
"""
import json
import shlex
import subprocess
import time

import cli
import conf
import kept
import running
import watch


def upper(text):
    return text[:1].upper() + text[1:]


def advice(error, cfg):
    """What to do about an error of restic's or the run's, for those a person can do something about."""
    e = (error or "").lower()
    if "isn't there, so it was left out" in e:
        return "Plug the disk in, or take the path out of backup.conf"
    if "isn't installed" in e:
        return ""                           # the error says the command
    if "already locked" in e or "unable to create lock" in e:
        return "Another restic holds it. If none runs: nightdrive backup restic unlock"
    if "no space" in e or "quota" in e or "disk full" in e:
        return "The place is full: make room there, or keep fewer (keep-… in backup.conf)"
    if "permission denied" in e or "publickey" in e or "host key" in e:
        return "Check that ssh or the folder lets you in without asking"
    if "password" in e:                     # after ssh's "Permission denied (publickey,password)"
        repository = cfg["repository"]
        if cfg["password-cmd"] != conf.keyring_cmd(repository):
            return "Check password-cmd in backup.conf"
        return "Give its password again: nightdrive backup setup %s --existing" % shlex.quote(repository)
    return "Back up now tries again"


def problem(cfg, st, timer, now=None):
    state, error, missing = st.get("state"), st.get("error") or "", (st.get("summary") or {}).get("missing")
    stale = cli.stale(st)
    hours = conf.age_hours(st.get("last_ok"), now)
    since = "No backup yet" if hours is None else "No backup in %d days" % (hours // 24)
    by_user = timer == "off by you"
    retry = "It tries again by itself every hour" if timer == "on" else "Back up now tries again"

    def out(kind, text, what):
        return {"kind": kind, "alert": kind != "waiting", "text": text, "advice": what}
    if state == "error":
        left_out = missing and "left out" in error      # the rest was backed up: not a failed backup
        text = upper(error) if left_out else "The last try failed: " + (error or "no reason given")
        return out("failed", text + (". " + since if stale else ""), advice(error, cfg))
    if stale and by_user:
        # Their own choice, and watch.py reminds of it weekly: nothing is broken
        return out("waiting", since + ". The daily backup is off, as you turned it off", "")
    if stale and timer == "stopped":
        return out("stale", since + ": the daily backup isn't running", "Turn Daily backup on")
    if stale:
        why = ": " + error if state in ("offline", "waiting") and error else ""
        return out("stale", since + why, retry)
    if state == "offline":
        return out("waiting", error or "The place is out of reach", retry)
    if state == "waiting":
        return out("waiting", upper(error), "Log in with your password to open it. " + retry)
    return None


def next_tick():
    """When the hourly timer fires next (Unix time), or None."""
    try:
        r = subprocess.run(["systemctl", "--user", "list-timers", "--all", "--output=json", cli.TIMER],
                           capture_output=True, text=True, timeout=10)
        at = json.loads(r.stdout)[0]["next"]
        return at / 1e6 if at else None
    except (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError):
        return None


def next_run(st, tick, now=None):
    """When the timer will start the next backup: its first hourly tick once one is due (cli.due). None without a
    tick to count from."""
    if not tick:
        return None
    now = time.time() if now is None else now
    age, wait = conf.age_hours(st.get("last_ok"), now), cli.DUE_HOURS
    if age is None:
        age, wait = conf.age_hours(st.get("setup"), now), cli.FIRST_WAIT_HOURS
    due_in = 0 if age is None else max(0, (wait - age) * 3600)
    while tick < now + due_in:
        tick += 3600
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(tick))


def status():
    st, broken = conf.read_status(), None
    try:
        cfg = conf.load()
    except (OSError, ValueError) as e:     # a run fails on it before it writes anything: only here is it told
        cfg, broken = {"repository": st.get("repository"), "path": []}, str(e)
    active = watch.timer_active() if cfg else None
    timer = watch.timer_word(active) if cfg else None
    snaps = kept.snapshots(cfg) if cfg else None
    out = {"configured": bool(cfg), "repository": cfg and cfg["repository"], "paths": cfg and cfg["path"],
           "state": st.get("state"), "error": st.get("error"), "last_try": st.get("last_try"),
           "last_ok": st.get("last_ok"), "last_prune": st.get("last_prune"), "last_check": st.get("last_check"),
           "summary": st.get("summary"), "stale": bool(cfg) and cli.stale(st),
           "timer": timer, "next_run": next_run(st, next_tick()) if active else None,
           "running": running.read(), "repository_size": st.get("size"), "repository_size_at": st.get("size_at"),
           "snapshots": None if snaps is None else len(kept.own(snaps)), "problem": None}
    if broken:
        out["problem"] = {"kind": "failed", "alert": True, "text": broken,
                          "advice": "Backups don't run until %s is right" % conf.CONF}
    elif cfg:
        out["problem"] = problem(cfg, st, timer)
    out["line"] = cli.line(dict(st, repository=out["repository"]))
    return out
