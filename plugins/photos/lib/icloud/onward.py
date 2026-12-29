"""What has come from iCloud goes on to Photos Cloud at once, and not by that one's own timer up to 15 minutes later"""
import time

from cloud import conf as cloud
from cloud import state
from cloud import units as uploads

from . import Stop

WAIT, LOOK = 600, 5     # s


def send(root, patient):
    """An upload by itself: it goes only when the user lets those, and waits for a network as they do. patient: waits for one under way, which
    has looked at the library before these came. One that takes longer is the first of a whole library: its timer comes after it"""
    try:
        got = cloud.get(root)
        if not got or got.get("reads") or got.get("auto") is False:
            return
        end = time.monotonic() + WAIT
        while patient and state.running(got["id"]) and time.monotonic() < end:
            time.sleep(LOOK)
        uploads.start(root, ["upload", "--auto"])
    except (Stop, OSError):        # it says itself what is wrong with it, and the photos are here
        pass
