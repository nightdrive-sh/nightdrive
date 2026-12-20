#!/usr/bin/env python3
"""`nightdrive backup`: this machine's disk, backed up with restic to a repository of your own (docs/backup.md).

    nightdrive backup setup [REPOSITORY] [--path P]… [--password-cmd CMD] [--existing] [--no-timer]
                                            without REPOSITORY it asks (ask_setup.py)
    nightdrive backup run [--due] [--quiet] [--json] [--background]
    nightdrive backup status [--json]       overview.py; never asks the network
    nightdrive backup snapshots [--json] [--cached]
    nightdrive backup unreadable [--json]   the files the last backup couldn't read
    nightdrive backup excludes              the path of the file of what is left out
    nightdrive backup check [--read-data 5%]
    nightdrive backup restore [SNAPSHOT] TARGET [--include PATH]…
    nightdrive backup versions PATH [--at SNAPSHOT] [--json]    a file's or folder's earlier versions (versions.py)
    nightdrive backup fetch SNAPSHOT PATH [--into FOLDER] [--json]   one of them back, never over the present one
    nightdrive backup claude run|versions|fetch …  the same for Claude's tools, in its folders (claude.py)
    nightdrive backup timer on|off
    nightdrive backup watch [--json]        warn when the last backup is STALE_DAYS old, timer or not (watch.py)
    nightdrive backup restic ARGS…          restic itself, on this repository (mount, find, diff…)

The timer starts `run --due --quiet` every hour, and a backup runs when the last good one is DUE_HOURS old: a laptop
asleep at night or away from the network is backed up at its next chance, not skipped for a day. A repository out of
reach isn't an error until no backup has gone through in STALE_DAYS.
"""
import argparse
import fcntl
import getpass
import json
import os
import secrets
import socket
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conf  # noqa: E402
import restic  # noqa: E402
import backup_signal  # noqa: E402
import kept  # noqa: E402
import programs  # noqa: E402
import running  # noqa: E402
import versions  # noqa: E402

DUE_HOURS = 20          # a backup a day, a little early so it doesn't drift later each day
FIRST_WAIT_HOURS = 1    # the timer's first backup waits this long after setup (a run by hand starts at once)
STALE_DAYS = 3          # out of reach for this long: the run fails, and the unit's failure notice says so
PRUNE_DAYS = 7          # forget --prune weekly: it rewrites packs, too slow for every run
CHECK_DAYS = 30         # check --read-data-subset monthly
CHECK_SUBSET = "5%"
TAG = "nightdrive"      # Nightdrive's snapshots, the only ones its prune touches

TIMER = "nightdrive-backup.timer"
# The timer's file in this repo, enabled by its path so "on" after "off" links it again (as cli.py of the Hub)
TIMER_SRC = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "systemd", "user", TIMER)
KEYRING_LOCKED = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "quickshell", "kit",
                              "keyring.py")


class Busy(RuntimeError):
    pass


class Lock:
    """One run at a time on this machine: the timer's and one started by hand would otherwise both back up. While it is
    held, running.json says what is done (running.py)."""

    def __init__(self, what="backup"):
        self.what = what

    def __enter__(self):
        conf.STATE_DIR.mkdir(parents=True, exist_ok=True)
        self.f = open(conf.STATE_DIR / "lock", "w")
        try:
            fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.f.close()
            raise Busy("A backup or check is already running.") from None
        running.start(self.what)
        return self

    def __exit__(self, *exc):
        running.stop()
        self.f.close()


def timer(on):
    """The systemd user timer on or off. NIGHTDRIVE_BACKUP_NO_TIMER leaves it alone, for tests with a throwaway home.
    Off is remembered as the person's choice (conf.TIMER_OFF), which watch.py reminds of only weekly."""
    if not os.environ.get("NIGHTDRIVE_BACKUP_NO_TIMER"):
        cmd = ["systemctl", "--user", "enable" if on else "disable", "--now",
               os.path.normpath(TIMER_SRC) if on else TIMER]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("systemctl: " + (r.stderr.strip() or "failed"))
    conf.timer_off(not on)
    if os.environ.get("NIGHTDRIVE_BACKUP_NO_TIMER"):
        return "left alone (NIGHTDRIVE_BACKUP_NO_TIMER)"
    return "on" if on else "off"


def keyring_locked(cfg):
    """True when the password comes from the keyring and it is locked (after a reboot, before the login): asking then
    would pop a prompt at night, so the run waits for the next hour."""
    if not cfg["password-cmd"].startswith("secret-tool ") or not os.path.exists(KEYRING_LOCKED):
        return False
    return subprocess.run([sys.executable, KEYRING_LOCKED], capture_output=True).returncode == 0


def due(st, hours=DUE_HOURS):
    age = conf.age_hours(st.get("last_ok"))
    if age is None and st.get("setup"):
        # Never backed up: setup turns the timer on, and its first hour would start hundreds of GB at once, before
        # backup-excludes.txt could be looked over (restic reads it only as it starts)
        return conf.age_hours(st["setup"]) >= FIRST_WAIT_HOURS
    return age is None or age >= hours


def stale(st):
    """No backup in STALE_DAYS (counted from the setup before the first one)."""
    age = conf.age_hours(st.get("last_ok") or st.get("setup"))
    return age is not None and age >= STALE_DAYS * 24


def run_backup(only_if_due=False):
    """One backup, then the weekly prune and the monthly check when they are due. Returns the status."""
    cfg = conf.load()
    if not cfg:
        raise LookupError("Backup isn't set up: nightdrive backup setup REPOSITORY")
    st = conf.read_status()
    if not st.get("setup") and not st.get("last_ok"):
        # A backup.conf written by hand, or a status lost: without a start to count from, a repository out of reach
        # would stay "offline" for good and never become stale
        st["setup"] = conf.now()
    if only_if_due and not due(st):
        return dict(st, skipped="not due")
    st.update(repository=cfg["repository"], last_try=conf.now(), error=None)
    st.pop("skipped", None)
    try:
        with Lock():
            if keyring_locked(cfg):
                st.update(state="waiting", error="the keyring is locked")
            else:
                restic.reachable(cfg)
                programs.save()
                summary = restic.backup(programs.with_lists(cfg), conf.ensure_excludes(), TAG, running.progress)
                files = summary.pop("unreadable_files")
                st.update(state="ok", last_ok=conf.now(), summary=summary)
                for_later(kept.save_unreadable, cfg, files)
                for_later(kept.refresh_snapshots, cfg)
                if summary.get("missing"):
                    # The rest went into the snapshot, but a folder left out without a word (a typo, a disk not
                    # plugged in) would be missing from every backup: an error once a day, until it is there again
                    st.update(state="error", error="%s isn't there, so it was left out (a path in %s)"
                              % (", ".join(summary["missing"]), conf.CONF))
                # Written now too: the prune and the check may take long, and a run killed in them has backed up
                conf.write_status(st)
                if due(dict(last_ok=st.get("last_prune")), PRUNE_DAYS * 24):
                    running.phase("prune")
                    restic.forget(cfg, TAG)
                    st["last_prune"] = conf.now()
                    for_later(kept.refresh_snapshots, cfg)
                    size = for_later(restic.size, cfg)
                    if size is not None:
                        st.update(size=size, size_at=conf.now())
                if due(dict(last_ok=st.get("last_check")), CHECK_DAYS * 24):
                    running.phase("check")
                    restic.check(cfg, CHECK_SUBSET)
                    st["last_check"] = conf.now()
    except restic.Offline as e:
        st.update(state="offline", error=str(e))
    except RuntimeError as e:        # restic missing or failing; Busy is raised to the caller
        if isinstance(e, Busy):
            raise
        st.update(state="error", error=str(e))
    conf.write_status(st)
    return st


def for_later(fn, *args):
    """What the page shows later (kept.py): nice to have, so its failure isn't the backup's."""
    try:
        return fn(*args)
    except (RuntimeError, OSError, ValueError, KeyError):
        return None


def background():
    """`run` on its own, so it goes on when the one who asked is gone (Settings › Backup in Quickshell, which may
    restart under it): a unit of the user's systemd at the timer's low priority, or a session of its own without one
    (a container). This home's folders go with it, as the unit would otherwise back up by the real home's settings."""
    argv = [sys.executable, os.path.abspath(__file__), "run", "--quiet"]
    if not os.environ.get("NIGHTDRIVE_BACKUP_NO_TIMER"):
        keep = ["--setenv=%s=%s" % (k, os.environ[k]) for k in ("HOME", "PATH", "XDG_CONFIG_HOME", "XDG_STATE_HOME")
                if k in os.environ]
        try:
            r = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--unit=nightdrive-backup-now",
                                "--property=Nice=19", "--property=IOSchedulingClass=idle"] + keep + ["--"] + argv,
                               capture_output=True, timeout=10)
            if r.returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000:
            return "%.0f %s" % (n, unit) if unit == "B" else "%.1f %s" % (n, unit)
        n /= 1000
    return "%.1f TB" % n


def line(st):
    """The status in a sentence, for the terminal and Claude's backup_status."""
    if not st.get("repository"):
        return "Not set up (nightdrive backup setup REPOSITORY)."
    last = st.get("last_ok") or "never"
    s = st.get("summary") or {}
    text = "Last backup: %s" % last
    if s and st.get("last_ok"):
        text += " (%d files, %s new, %.0f s)" % (s.get("total_files_processed", 0), size(s.get("data_added", 0)),
                                                 s.get("total_duration", 0))
        if s.get("unreadable"):
            text += "; %d files couldn't be read" % s["unreadable"]
        if s.get("missing"):
            text += "; %d path%s not there" % (len(s["missing"]), "" if len(s["missing"]) == 1 else "s")
    if st.get("state") not in (None, "ok"):
        text += ". Then %s: %s" % (st["state"], st.get("error"))
    if stale(st):
        text += ". No backup in %d days or more." % STALE_DAYS
    return text


def cmd_run(a):
    if a.background:
        need_cfg()
        if running.read():
            print("A backup or check is already running.")
        else:
            background()
            print("Started: nightdrive backup status follows it.")
        return 0
    try:
        st = run_backup(a.due)
    except LookupError as e:
        if a.quiet:
            return 0                    # the timer of a machine where backup was never set up or was removed
        print(e, file=sys.stderr)
        return 1
    except Busy as e:
        if a.json:              # as a run not due: the status as it is, and why nothing ran
            print(json.dumps(dict(conf.read_status(), skipped="busy", error=str(e)), indent=1))
        elif not a.quiet:
            print(e)
        return 0
    if a.json:
        print(json.dumps(st, indent=1))
    elif not a.quiet or st.get("state") == "error" or (st.get("state") != "ok" and stale(st)):
        if not st.get("skipped"):
            print(line(st), file=sys.stderr if st.get("state") != "ok" else sys.stdout)
    failed = st.get("state") == "error" or (st.get("state") != "ok" and stale(st))
    backup_signal.send(st, failed)
    if st.get("skipped"):
        return 0
    return 1 if failed else 0


def cmd_status(a):
    import overview     # here: it imports this file, as watch.py does
    if not a.json:
        conf.load()     # a broken backup.conf is this command's error; --json says it as the problem
    out = overview.status()
    if a.json:
        print(json.dumps(out, indent=1))
        return 0
    if out["configured"]:
        print("Repository: %s\nPaths: %s" % (out["repository"], " ".join(out["paths"])))
    print(out["line"])
    if out["running"]:
        print("Running now (%s%s)." % (out["running"]["what"], ", %d %%" % out["running"]["percent"]
                                       if out["running"].get("percent") is not None else ""))
    return 0


def new_password():
    return secrets.token_urlsafe(32)


def keyring_store(repository, password):
    r = subprocess.run(["secret-tool", "store", "--label", "Nightdrive backup (%s)" % repository,
                        "service", conf.KEYRING_SERVICE, "repository", repository],
                       input=password, text=True, capture_output=True)
    if r.returncode:
        raise RuntimeError("secret-tool store: " + (r.stderr.strip() or "failed"))


def keyring_clear(repository):
    subprocess.run(["secret-tool", "clear", "service", conf.KEYRING_SERVICE, "repository", repository],
                   capture_output=True)


def keyring_get(repository):
    """The repository's password in the keyring, or None."""
    r = subprocess.run(["secret-tool", "lookup", "service", conf.KEYRING_SERVICE, "repository", repository],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 and r.stdout else None


def cmd_setup(a):
    if not a.repository:
        import ask_setup
        if not ask_setup.fill(a, conf.load()):
            return 1
    restic.binary()
    old = conf.load()
    if old and old["repository"] != a.repository and not a.force:
        print("Backup is set up for %s already: --force sets it up for %s instead." % (old["repository"], a.repository),
              file=sys.stderr)
        return 1
    # Setup again keeps what the settings had: the keep-* values, the paths unless --path is given, and for the same
    # repository its password command (a password manager's would otherwise give way to a new keyring password)
    before = conf.raw() or {}
    same = bool(old) and old["repository"] == a.repository
    password_cmd = a.password_cmd or (same and before.get("password-cmd")) or None
    if password_cmd == conf.keyring_cmd(a.repository):
        password_cmd = None         # the keyring's own, which a setup again may have to ask for (a lost keyring)
    keep = {k: before[k] for k in conf.KEEP if k in before}
    text = conf.render(a.repository, a.path or before.get("path"), password_cmd, keep)
    cfg = conf.parse(text)
    cfg.update(repository=a.repository, **{"password-cmd": password_cmd or conf.keyring_cmd(a.repository)})
    try:
        restic.reachable(cfg, setup=True)
    except restic.Offline as e:
        print("Can't reach the repository: %s" % e, file=sys.stderr)
        return 1
    # A password made or typed here goes into the keyring first, as restic reads it through password-cmd; a setup
    # that fails takes it out again, and one that was there before is left as it was
    generated, stored, had = None, False, None if password_cmd else keyring_get(a.repository)

    def undo():
        if stored and had:
            keyring_store(a.repository, had)
        elif stored:
            keyring_clear(a.repository)
    kind, why = restic.why_not(cfg) if password_cmd or had else ("password", None)
    if not password_cmd and (not had or (a.existing and kind == "password")):
        password = getpass.getpass("The repository's password: ") if a.existing else new_password()
        keyring_store(a.repository, password)
        generated, stored = (None if a.existing else password), True
        kind, why = restic.why_not(cfg)
    if not kind:
        print("Using the repository at %s." % a.repository)
    elif a.existing or kind == "timeout":
        undo()
        print(why, file=sys.stderr)
        return 1
    else:
        try:
            restic.init(cfg)
        except RuntimeError as e:
            undo()
            # Only a repository already there takes --existing: a folder that can't be made (a Storage Box's / rather
            # than its /home) needs another path
            hint = "\nA repository already there? setup --existing asks for its password."
            print("%s%s" % (e, hint if "already" in str(e) else ""), file=sys.stderr)
            return 1
        print("Made a new repository at %s." % a.repository)
    conf.save(text)
    excludes = conf.ensure_excludes()
    st = conf.read_status()
    if not old or old["repository"] != a.repository:
        st = {"setup": conf.now(), "repository": a.repository}
        conf.write_status(st)
    if a.no_timer:
        conf.timer_off(True)        # backing up by hand: watch.py reminds weekly, not daily
    if generated:
        print("\nIts password, also in this computer's keyring. Save it in your password manager now: without it\n"
              "nothing in the backup can be read, on this computer or another.\n\n    %s\n" % generated)
    print("Settings: %s; what is left out: %s" % (conf.CONF, excludes))
    if not a.no_timer:
        print("Backup every day (checked hourly): %s. The first starts in %d hour%s: look over what is left out "
              "first." % (timer(True), FIRST_WAIT_HOURS, "" if FIRST_WAIT_HOURS == 1 else "s"))
    print("nightdrive backup run starts the first one now; the first takes long, the next only the changes.")
    return 0


def cmd_snapshots(a):
    cfg = need_cfg()
    snaps = kept.snapshots(cfg) if a.cached else None
    if snaps is None:
        snaps = kept.refresh_snapshots(cfg)
    if a.json:
        # own: this computer's, as another may share the repository
        own = {s["id"] for s in kept.own(snaps)}
        print(json.dumps([dict(s, own=s["id"] in own) for s in snaps], indent=1))
        return 0
    for s in snaps:
        print("%s  %s  %s  %s" % (s.get("short_id", s["id"][:8]), s["time"][:19].replace("T", " "), s.get("hostname"),
                                  " ".join(s.get("paths", []))))
    if not snaps:
        print("No snapshots yet.")
    return 0


def cmd_unreadable(a):
    cfg = need_cfg()
    files = kept.unreadable(cfg)
    count = (conf.read_status().get("summary") or {}).get("unreadable", 0)
    if a.json:
        # files null: the last backup was before their names were kept
        print(json.dumps({"count": count, "files": files}, indent=1))
        return 0
    for f in files or []:
        print("%s  (%s)" % (f["path"], f["error"]))
    if not count:
        print("The last backup read every file.")
    elif not files:
        print("%d files; the next backup lists them." % count)
    elif count > len(files):
        print("… and %d more." % (count - len(files)))
    return 0


def cmd_excludes(a):
    print(conf.ensure_excludes())
    return 0


def cmd_check(a):
    cfg = need_cfg()
    # Under the run's lock: a backup that read status.json before the check and wrote it after would drop last_check
    with Lock("check"):
        restic.reachable(cfg)
        restic.check(cfg, a.read_data)
        st = conf.read_status()
        st["last_check"] = conf.now()
        conf.write_status(st)
    print("The repository is sound (%s of the data read back)." % a.read_data)
    return 0


def cmd_restore(a):
    cfg = need_cfg()
    target = os.path.abspath(os.path.expanduser(a.target))
    if os.path.exists(target) and (not os.path.isdir(target) or os.listdir(target)):
        print("%s isn't an empty folder: restore into a new one, then move what you need." % target, file=sys.stderr)
        return 1
    restic.reachable(cfg)
    snapshot = a.snapshot
    if snapshot == "latest":
        # restic's own latest is the repository's, whichever machine made it: this machine's is meant
        snapshot = restic.latest_own(cfg, TAG)
        if not snapshot:
            print("No backup of this computer (%s) in the repository: nightdrive backup snapshots lists them all, "
                  "and restore SNAPSHOT TARGET takes one." % socket.gethostname(), file=sys.stderr)
            return 1
    args = ["restore", snapshot, "--target", target]
    for p in a.include or []:
        args += ["--include", os.path.abspath(os.path.expanduser(p))]
    restic.run(cfg, args, capture=False)
    print("Restored into %s (the files under their full path, e.g. %s%s)." % (target, target, os.path.expanduser("~")))
    return 0


def cmd_restic(a):
    cfg = need_cfg()
    os.execve(restic.binary(), ["restic"] + a.args, restic.env(cfg))


def cmd_timer(a):
    print("Backup every day (checked hourly): " + timer(a.state == "on"))
    return 0


def cmd_watch(a):
    import watch        # here: watch.py imports this file
    return watch.main(a.json)


def need_cfg():
    cfg = conf.load()
    if not cfg:
        raise LookupError("Backup isn't set up: nightdrive backup setup REPOSITORY")
    return cfg


def main(argv=None):
    p = argparse.ArgumentParser(prog="nightdrive backup", description="This machine backed up with restic.")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("setup", help="the repository, its password in the keyring, and the daily timer")
    s.add_argument("repository", nargs="?",
                   help="asked if none; e.g. sftp:backup-server:/home/%s, or a folder on another disk" % socket.gethostname())
    s.add_argument("--path", action="append", help="what to back up (again for more); the home folder if none")
    s.add_argument("--password-cmd", help="a command that prints the password, instead of the keyring (op read …)")
    s.add_argument("--existing", action="store_true", help="a repository made before: ask for its password")
    s.add_argument("--no-timer", action="store_true", help="back up only when asked")
    s.add_argument("--force", action="store_true", help="replace a setup for another repository")
    s.set_defaults(fn=cmd_setup)
    r = sub.add_parser("run", help="back up now")
    r.add_argument("--due", action="store_true", help="only if the last backup is a day old (the timer's)")
    r.add_argument("--quiet", action="store_true", help="say nothing unless it fails")
    r.add_argument("--json", action="store_true")
    r.add_argument("--background", action="store_true", help="start it and return at once (status follows it)")
    r.set_defaults(fn=cmd_run)
    st = sub.add_parser("status", help="the last backup, and the last try's state")
    st.add_argument("--json", action="store_true")
    st.set_defaults(fn=cmd_status)
    sn = sub.add_parser("snapshots", help="the backups kept")
    sn.add_argument("--json", action="store_true")
    sn.add_argument("--cached", action="store_true", help="as the last run saw them, without the network")
    sn.set_defaults(fn=cmd_snapshots)
    u = sub.add_parser("unreadable", help="the files the last backup couldn't read")
    u.add_argument("--json", action="store_true")
    u.set_defaults(fn=cmd_unreadable)
    ex = sub.add_parser("excludes", help="the path of the file that says what is left out")
    ex.set_defaults(fn=cmd_excludes)
    c = sub.add_parser("check", help="verify the repository, reading back part of its data")
    c.add_argument("--read-data", default=CHECK_SUBSET, help="how much to read back (default %(default)s)")
    c.set_defaults(fn=cmd_check)
    rs = sub.add_parser("restore", help="a snapshot's files into an empty folder")
    rs.add_argument("snapshot", nargs="?", default="latest", help="its id; this computer's latest if none")
    rs.add_argument("target")
    rs.add_argument("--include", action="append", help="only this path (again for more)")
    rs.set_defaults(fn=cmd_restore)
    versions.add_commands(sub, need_cfg)
    import claude       # here: it reaches files_rules, which the rest of backup doesn't need
    claude.add_commands(sub, sys.modules[__name__])
    t = sub.add_parser("timer", help="the daily backup on or off")
    t.add_argument("state", choices=["on", "off"])
    t.set_defaults(fn=cmd_timer)
    w = sub.add_parser("watch", help="warn when the last backup is %d days old (on the day's first unlock)" % STALE_DAYS)
    w.add_argument("--json", action="store_true")
    w.set_defaults(fn=cmd_watch)
    x = sub.add_parser("restic", help="restic itself on this repository")
    x.add_argument("args", nargs=argparse.REMAINDER)
    x.set_defaults(fn=cmd_restic)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (LookupError, RuntimeError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1
    except OSError as e:        # a full disk, a folder that can't be written to: in words, not a traceback
        print("%s%s" % (e.strerror or e, ": %s" % e.filename if e.filename else ""), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
