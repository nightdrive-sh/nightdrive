"""backup.done and backup.failed on Nightdrive's signal bus (docs/signals.md, Dashboard #3773), from `nightdrive backup
run` once a run has ended; the catalogue entries are in config/signals/system.json.

A failure is what the run itself counts as one (its exit status 1): restic's error, or no backup in STALE_DAYS. Out of
reach for an hour, or a locked keyring, is only waiting, and tells nothing; nor does a run that wasn't due. Through
`signals emit`, which never waits; with no bus nothing happens. NIGHTDRIVE_SIGNALS names another command (the tests').
"""
import json
import os
import subprocess

SRC = "backup"


def command():
    return os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.expanduser("~/.config/hypr/scripts/signals")


def emit(topic, data, or_notify=False):
    """or_notify: with no bus, the signal's default notification shows anyway (backup.stale's, watch.py). Returns
    whether `signals emit` took it."""
    try:
        return subprocess.run([command(), "emit", topic, "--json", json.dumps(data, ensure_ascii=False), "--src", SRC, "-q"]
                       + (["--or-notify"] if or_notify else []),
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def signal(st, failed):
    """(topic, data) for a run's status, or None. failed: the run's own verdict (cli.cmd_run's exit status)."""
    if st.get("skipped"):
        return None
    if st.get("state") == "ok":
        s = st.get("summary") or {}
        return "backup.done", {"size": s.get("data_added", 0), "files": s.get("total_files_processed", 0),
                               "unreadable": s.get("unreadable", 0), "seconds": round(s.get("total_duration", 0))}
    if failed:
        return "backup.failed", {"state": st.get("state") or "error", "error": st.get("error") or ""}
    return None


def send(st, failed):
    s = signal(st, failed)
    if s:
        emit(*s)
