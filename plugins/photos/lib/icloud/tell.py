"""photos.icloud.signin and .error on the signal bus (../../signals.json), whose default rules are the only notifications a fetch shows"""
import time

from cloud import tell as cloud


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t))


def signin(since):
    cloud.emit("photos.icloud.signin", {"since": _iso(since), "text": "Apple asks to sign in again, as it does every few months. "
                                        "Until then new photos stay in iCloud: photos icloud signin in a terminal."})


def error(since, text, count=0):
    cloud.emit("photos.icloud.error", {"since": _iso(since), "text": text, "count": count})
