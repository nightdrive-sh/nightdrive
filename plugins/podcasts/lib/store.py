"""Podcasts' files on this computer (#5739): ~/.local/share/nightdrive/podcasts, which the Hub carries to the other
devices (config/hub/lib/podcasts_rule.py). The Hub's docs/podcasts.md has every file's fields.

    subs/<podcast>.json                 a subscription
    feeds/<podcast>.json                its episodes, as fetched (by the Hub, or here where no Hub does)
    places/<podcast>/<episode>.json     how far an episode was listened to, and whether it was heard
    queue.json, now.json                Up Next; what plays, or played last
    fetcher.json                        who fetches the feeds, and which fail

An episode's id is <podcast>/<episode>. Every change is made under one lock, which the Hub's sync takes too, and written
whole through a rename, so the window, the command and a sync never see half a file or lose one another's change.
"""
import json
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

import merge

sys.path.append(str(Path(__file__).resolve().parents[2] / "tasks/lib"))
import file_lock  # noqa: E402

HUB_LATE = 3 * 24 * 3600        # s: a Hub that hasn't said it fetches for so long doesn't (it says so once a day)


class Error(Exception):
    """What can't be done, with the reason for the person."""


class Offline(Error):
    """No answer at all: this computer's network, perhaps, rather than the feed."""


def _dir(variable, default):
    return Path(os.environ.get(variable) or Path.home() / default)


def root():
    return _dir("XDG_DATA_HOME", ".local/share") / "nightdrive/podcasts"


def state():
    """This computer's own: what was told of already, the feeds' ETags. Never synced."""
    return _dir("XDG_STATE_HOME", ".local/state") / "nightdrive/podcasts"


def host():
    return os.environ.get("NIGHTDRIVE_HOST") or socket.gethostname().split(".")[0] or "this computer"


def locked():
    root().mkdir(parents=True, exist_ok=True, mode=0o700)
    return file_lock.hold(root() / ".lock", busy="The podcasts are being changed: try again.")


def write_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")     # 600: a private feed's address opens it
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def read(path):
    """A file of the collection, or None when it isn't there or isn't what it should be."""
    try:
        return merge.parse(path, (root() / path).read_bytes())
    except OSError:
        return None


def write(path, doc):
    if doc != read(path):
        write_file(root() / path, merge.dump(doc))


def remove(path):
    (root() / path).unlink(missing_ok=True)


def read_state(name):
    try:
        d = json.loads((state() / name).read_bytes())
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def write_state(name, doc):
    if doc != read_state(name):
        write_file(state() / name, merge.dump(doc))


def ids(kind):
    """The podcasts of subs/ or feeds/."""
    try:
        names = os.listdir(root() / kind)
    except OSError:
        return []
    return sorted(n[:-5] for n in names if merge.ours("%s/%s" % (kind, n)))


# --- Deleted here on purpose ---

ENDED = "ended.json"        # state: {file: when}


def ended():
    """The files deleted here on purpose: the Hub's rule deletes only them for the others. Beside the folder, not in it, so
    that losing the folder doesn't look like unsubscribing."""
    return read_state(ENDED)


def files_of(pid):
    return ["subs/%s.json" % pid, "feeds/%s.json" % pid]


def set_ended(add=(), remove=()):
    d = {path: t for path, t in ended().items() if path not in remove}
    d.update({path: int(time.time()) for path in add})
    write_state(ENDED, d)


def forget_ended():
    """What was ended and is there again (subscribed to again, here or elsewhere; an unsubscribing that broke off) is no
    longer: lost later, it comes back. The caller holds the lock, so no unsubscribing is half way."""
    d = ended()
    there = {path for path in d if (root() / path).exists()}
    set_ended(remove=there | {f for path in there if path.startswith("subs/") for f in files_of(path[5:-5])})


# --- Changes with a time ---

def change(path, **fields):
    """path's file with these fields, changed now, over what is there. The caller holds the lock."""
    old = read(path) or {}
    write(path, {**old, "v": 1, **fields, "by": host(), "at": merge.stamp(time.time() * 1000, old.get("at"))})


def place(ep):
    return read("places/%s.json" % ep) or {"place": 0, "played": False, "at": 0}


def set_place(ep, seconds, played=False, secs=0):
    """secs: the episode's length when it is known better than its feed says (the player's)"""
    fields = {"id": ep, "place": round(seconds, 1), "played": played}
    if secs:
        fields["secs"] = round(secs)
    change("places/%s.json" % ep, **fields)


def queue():
    return (read(merge.QUEUE) or {"items": []})["items"]


def set_queue(items):
    if items != queue():
        if len(items) > merge.QUEUE_MAX:
            raise Error("Up Next is full (%d episodes)" % merge.QUEUE_MAX)
        if read(merge.QUEUE) is None:
            started_anew(merge.QUEUE)
        change(merge.QUEUE, items=items)


ANEW = "anew.json"          # state: {file: when}


def started_anew(path):
    """path is made with nothing to go by: the first ever, or it was lost or broken here. The next sync then adds the
    Hub's to it (podcasts_rule.begin), or a queue lost here would be emptied everywhere. A broken one is kept aside."""
    if (root() / path).exists():
        state().mkdir(parents=True, exist_ok=True, mode=0o700)
        os.replace(root() / path, state() / ("broken-" + path))
    write_state(ANEW, {**read_state(ANEW), path: time.time()})


def now():
    return (read(merge.NOW) or {}).get("episode")


def set_now(snapshot):
    change(merge.NOW, episode=snapshot)


# --- Who fetches the feeds ---

def joined():
    """Whether this computer has joined a Hub (config/hub/lib/settings.py's file)."""
    return (_dir("XDG_CONFIG_HOME", ".config") / "nightdrive/hub.json").is_file()


def hub_fetches():
    """Whether the Hub's service fetches the feeds, so this computer needn't: it says so in fetcher.json each day."""
    f = read(merge.FETCHER)
    return bool(f) and f["by"] == "hub" and joined() and time.time() - f["at"] < HUB_LATE
