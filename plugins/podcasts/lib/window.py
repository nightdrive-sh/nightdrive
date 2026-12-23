"""What the window (app/, #5740) reads and does besides the commands a person writes: everything it shows at once (view),
a line at each change of the files (watch), and how far one is sent to the Hub at once (push)."""
import os
import subprocess
import sys
from pathlib import Path

import changes
import episodes
import known
import media
import store

sys.path.append(str(Path(__file__).resolve().parents[2] / "tasks/lib"))
NIGHTDRIVE = Path(__file__).resolve().parents[3] / "bin/nightdrive"
PUSH_WAIT = "20"        # s the Hub is tried for


def page(pid):
    """A podcast's page: its row and its episodes. Of one only looked at, each episode has its feed's address (`feed`),
    which the commands need to find it. None when it is neither here nor looked at in the last days."""
    doc = store.read("feeds/%s.json" % pid) or changes.looked(pid, changes.KEEP)
    if not doc:
        return None
    p = episodes.podcast(pid, doc)
    feed = {} if p["subscribed"] else {"feed": doc["feed"]}
    return {**p, "items": [{**e, **feed} for e in episodes.of_podcast(pid, doc)]}


def view(shown="", also=()):
    """The subscriptions, New episodes, Up Next and what plays, each episode with what it is about, and this computer's
    downloads. `by` and `at` of an episode: the device its place was last changed on, and when (ms). shown: the podcast
    whose page is open, which comes along. also: episodes shown from elsewhere (For you's), of which only what was done to
    them is told, {episode: {place, played, …}}."""
    media.tidy()
    podcasts = episodes.subscriptions()
    about, subs = {}, set(store.ids("subs"))
    for e in store.queue() + [store.now()]:
        pid = e["id"].partition("/")[0] if e else ""
        if pid and pid not in about:
            about[pid] = {x["id"]: x for x in (store.read("feeds/%s.json" % pid) or {}).get("episodes") or []}

    def told(e):
        x = about[e["id"].partition("/")[0]].get(e["id"].partition("/")[2]) or {}
        pid = e["id"].partition("/")[0]
        return {**e, "about": x.get("about") or "", "link": x.get("link") or "", **({} if pid in subs else {"feed": known.feed(pid)})}
    now, queued = episodes.playing(), {e["id"] for e in store.queue()}
    done = {ep: {k: v for k, v in episodes.with_place({"id": ep}, queued).items() if k in ("place", "played", "queued", "at", "by")} for ep in also}
    return {"host": store.host(), "podcasts": podcasts, "new": episodes.new(), "queue": [told(e) for e in episodes.up_next()],
            "now": told(now) if now else None, "downloads": media.have(),
            "also": done, **({"page": page(shown)} if shown else {})}


def watch():
    import watch as inotify     # Tasks'

    class Watcher(inotify.Watcher):
        """The folders two deep too: places/<podcast>/"""

        def setup(self):
            if not super().setup():
                return False
            for name in inotify.names(self.root + "/places"):
                self.add("%s/places/%s" % (self.root, name))
            return True
    inotify.libc.prctl(inotify.PR_SET_PDEATHSIG, 15)
    w = Watcher(store.root())
    whole, changed = w.setup(), False
    while True:
        events = w.events(inotify.QUIET if changed else None)
        if not events and changed:
            print("changed", flush=True)
            changed = False
        for _, name, mask in events:
            if whole and mask & inotify.IN_IGNORED:
                continue
            if not whole or mask & inotify.IN_ISDIR:
                was, whole = whole, w.setup()
                changed = changed or whole and not was
            changed = changed or whole and inotify.relevant(name)


def push():
    """Podcasts alone synced now, in the background: paused here, the phone goes on from the same place. Where the live
    sync runs it does the same half a second later; this is for where it doesn't."""
    if store.joined():
        subprocess.Popen([str(NIGHTDRIVE), "hub", "sync", "--only", "podcasts", "--quiet", "--wait", PUSH_WAIT],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, env={**os.environ})
