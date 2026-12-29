"""The timer that fetches (systemd/nightdrive-photos-icloud.timer), on while the user has turned that on and is signed in"""
import os
import signal
from pathlib import Path

import library
from cloud import progress
from cloud import units as cloud

from . import conf, session

UNIT = "nightdrive-photos-icloud"


def follow():
    """The timer after the settings. Only for the user's usual library, which is the one it runs for"""
    if not cloud.own_home() or os.environ.get("PHOTOS_DIR"):
        return
    got = conf.get(str(library.root()))
    if got and got["auto"] and session.account():
        cloud._systemctl("link", str(cloud.SYSTEMD / f"{UNIT}.service"))
        cloud._systemctl("enable", "--now", str(cloud.SYSTEMD / f"{UNIT}.timer"))
    else:
        cloud._systemctl("disable", "--now", f"{UNIT}.timer")


def stop():
    """Ends a fetch under way. What it had halfway is in its hidden folder, and the next one begins it again"""
    if got := progress.read("icloud"):
        try:
            if b"photos.py" in Path(f"/proc/{got['pid']}/cmdline").read_bytes():
                os.kill(got["pid"], signal.SIGTERM)
        except OSError:
            pass
