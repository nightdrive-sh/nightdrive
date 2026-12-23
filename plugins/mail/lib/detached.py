"""A command run outside the caller, in a unit of its own: the mail sync's service would end a waiting child with itself
(notify.py's notifications, classify.py's sync)."""

import os
import shutil
import subprocess

# It starts from the user manager's environment: carry over which notmuch database and which Mail this is
KEEP = ("NOTMUCH_CONFIG", "NOTMUCH_PROFILE", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")


def run(cmd):
    """systemd-run is waited for (it returns once the unit is there): left running as a child, it could be killed with the
    oneshot service before it got there, and the notification was lost (#3326, as Tasks' were)."""
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("systemd-run") and os.environ.get("XDG_RUNTIME_DIR"):
        env = [f"--setenv={k}={os.environ[k]}" for k in KEEP if k in os.environ]
        try:
            if subprocess.run(["systemd-run", "--user", "--quiet", "--collect", *env, "--", *cmd], timeout=20,
                              **quiet).returncode == 0:
                return
        except subprocess.TimeoutExpired:
            return   # started, probably: a second one would show it twice
        except OSError:
            pass
    subprocess.Popen(cmd, start_new_session=True, **quiet)
