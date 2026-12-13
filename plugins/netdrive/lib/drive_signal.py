"""netdrive.mounted and netdrive.failed on Nightdrive's signal bus (docs/signals.md, Dashboard #3772), from the drive's
own service (nightdrive-netdrive@.service): ExecStartPost runs `netdrive mounted NAME` once rclone says it is mounted
(Type=notify's READY), and ExecStopPost's `netdrive release NAME` tells a failure from systemd's SERVICE_RESULT. The
catalogue entries are in ../signals.json.

A drive that keeps failing is started again every 30 s (Restart=on-failure): only its first failure is told, until it
mounts again (a marker in the runtime dir), so a rule's "tell me" doesn't come twice a minute. A plain stop, a
drive waiting for its host (it doesn't fail, it waits) and one unmounted by another program tell nothing: that may be
an Eject the user meant, and a rule's alarm mustn't follow it (#5054). Through `signals emit`, which never waits; with
no bus (or no Nightdrive) nothing happens. NIGHTDRIVE_SIGNALS names another command (the tests' own).
"""
import json
import os
import subprocess

import state

SRC = "netdrive"


def command():
    return os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.expanduser("~/.config/hypr/scripts/signals")


def marker(name):
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return os.path.join(base, "nightdrive", f"netdrive-failed-{name}")


def emit(topic, data):
    try:
        subprocess.run([command(), "emit", topic, "--json", json.dumps(data, ensure_ascii=False), "--src", SRC, "-q"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def mounted(name, path):
    try:
        os.remove(marker(name))
    except OSError:
        pass
    emit("netdrive.mounted", {"name": name, "path": path})


def reason(status_text, result, code, status):
    """In words: the service's last status line (a refusal, a key that wouldn't load) unless it only said Mounting,
    then how rclone ended. rclone's own status, its cache's numbers, is no reason."""
    status_text = state.own_words(status_text)
    if status_text and status_text != "Mounting" and not status_text.startswith("Waiting for"):
        return status_text
    return f"rclone stopped ({result}{': ' + code + ' ' + status if code else ''})"


def stopped(name, env=None, status_text=""):
    """ExecStopPost's: netdrive.failed when the service didn't end well, the first time. True when it was sent."""
    env = os.environ if env is None else env
    result = env.get("SERVICE_RESULT", "")
    if result in ("", "success"):
        return False
    m = marker(name)
    if os.path.exists(m):
        return False
    try:
        os.makedirs(os.path.dirname(m), mode=0o700, exist_ok=True)
        open(m, "w").close()
    except OSError:
        pass
    emit("netdrive.failed", {"name": name, "reason": reason(status_text, result, env.get("EXIT_CODE", ""),
                                                            env.get("EXIT_STATUS", ""))})
    return True
