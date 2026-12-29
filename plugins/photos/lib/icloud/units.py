"""The timer that fetches (systemd/nightdrive-photos-icloud.timer), on while the user has turned that on and is signed in"""
import os
import signal
from pathlib import Path

import library
from cloud import progress
from cloud import units as cloud

from . import Stop, conf, session

UNIT = "nightdrive-photos-icloud"
AUTO = "auto"       # progress.py's what of the timer's; one asked for is "fetch"


def follow():
    """The timer after the settings. Only for the user's usual library, which is the one it runs for"""
    if not cloud.own_home() or os.environ.get("PHOTOS_DIR"):
        return
    # Signed out, it is off whatever the settings say, and though they can't be read
    if session.account() and (got := conf.get(str(library.root()))) and got["auto"]:
        cloud._systemctl("link", str(cloud.SYSTEMD / f"{UNIT}.service"))
        cloud._systemctl("enable", "--now", str(cloud.SYSTEMD / f"{UNIT}.timer"))
    else:
        cloud._systemctl("disable", "--now", f"{UNIT}.timer")


def start(root, by_itself):
    """A fetch on its own, for the window. One that goes on already will do; how it goes is in progress.py's file and auto.py's"""
    if got := progress.read("icloud"):
        if got["what"] == "look":
            raise Stop("busy", "Photos is looking through iCloud already.")
        return
    cloud.apart(root, ["icloud", "fetch", "--auto" if by_itself else "--apart"], f"{UNIT}-now", "photos from iCloud, as asked in the window")


def stop(by_itself=False):
    """Ends a fetch under way; by_itself: only the timer's. What it had halfway is in its hidden folder, and the next one begins it again"""
    if (got := progress.read("icloud")) and (got["what"] == AUTO or not by_itself):
        try:
            if b"photos.py" in Path(f"/proc/{got['pid']}/cmdline").read_bytes():
                os.kill(got["pid"], signal.SIGTERM)
        except OSError:
            pass
