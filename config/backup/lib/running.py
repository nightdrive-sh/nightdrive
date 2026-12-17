"""What `nightdrive backup` is doing right now, for `status` (Settings › Backup follows it, #1615): running.json beside
status.json, written while the run's lock is held (cli.Lock) and taken away with it.

    {"pid", "start", "what": "backup" | "prune" | "check", "since", "percent", "bytes_done", "total_bytes"}

The lock itself isn't tried to find out: a status read that held it for a moment would turn away a run starting just
then. A file left by a run that was killed is told by its process: the pid is gone, or is another one's by now (start,
its start time from /proc).
"""
import json
import os

import conf


def path():
    return conf.STATE_DIR / "running.json"


def proc_start(pid):
    """The process's start time in clock ticks since boot, or None when there is none."""
    try:
        with open("/proc/%d/stat" % pid) as f:
            # The command's name in parentheses may hold spaces and parentheses: the fields are counted after it
            return int(f.read().rpartition(")")[2].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def write(data):
    # Only for showing: a full disk must not fail the backup over it
    try:
        conf.write_atomic(path(), json.dumps(data) + "\n")
    except OSError:
        pass


def start(what):
    write({"pid": os.getpid(), "start": proc_start(os.getpid()), "what": what, "since": conf.now()})


def phase(what):
    """The run's next step, its progress from the start."""
    now = read() or {}
    write({"pid": os.getpid(), "start": proc_start(os.getpid()), "what": what, "since": now.get("since") or conf.now()})


def progress(msg):
    """restic's own progress line (backup --json, message_type status) into the file."""
    now = read()
    if now:
        now.update(percent=round(100 * (msg.get("percent_done") or 0)), bytes_done=msg.get("bytes_done", 0),
                   total_bytes=msg.get("total_bytes", 0))
        write(now)


def stop():
    path().unlink(missing_ok=True)


def read():
    """What runs now, or None."""
    try:
        data = json.loads(path().read_text())
        alive = data["start"] is not None and proc_start(int(data["pid"])) == data["start"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return data if alive else None
