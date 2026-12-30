"""`nightdrive hub live`: a sync within seconds of a change on either side, not at the timer's next round (#4069).

Companion reads Tasks, Notes and Inbox through the Hub alone (#4061), so a task added on the desktop has to be there in
a few seconds, and one added on the phone here as soon. Two things start a sync (cli.run_sync, the same one the timer
and `nightdrive hub sync` run):

- This computer: an inotify watch on each app's folder (the rule's watcher()). A burst of writes is one look, once the
  folder has been quiet for QUIET seconds, and a sync only when the files differ from the manifest: a sync's own
  writes match it, so they don't start another.
- The Hub: one waiting changes request per collection (protocol.md › Changes, wait), held open up to WAIT seconds.
  When it answers with a change made elsewhere, a sync; with this computer's own writes coming back, nothing.

Nothing to do costs nothing: the watch sleeps in select, and a quiet Hub is one request every WAIT seconds. A Hub out
of reach is tried again after RETRY seconds, longer each time, and the first answer after it starts a sync, which sends
what waited meanwhile. A sync that didn't reach the Hub is tried again by itself too (AGAIN): a waiting request lives
through a cut of some seconds, so nothing else would tell that the Hub is back (#6074). The timer
(nightdrive-hub-sync.timer) stays as the fallback. Runs as nightdrive-hub-live.service, on and off with the timer
(cli.timer); it ends by itself when this computer leaves the Hub.
"""
import os
import select
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apps  # noqa: E402
import client as hubclient  # noqa: E402
import manifest as mf  # noqa: E402
import settings  # noqa: E402
import trouble  # noqa: E402

QUIET = 0.5         # seconds without writes before a burst in an app's folder is looked at
WAIT = 50           # seconds the Hub holds a changes request (its most is 55: protocol.md)
SLACK = 15          # the request's own timeout is WAIT + SLACK: the Hub answers at WAIT, a lost connection fails
RETRY = (2, 5, 15, 30, 60)      # seconds before trying an unreachable Hub again, one step longer per failure
# Seconds before a sync that didn't reach the Hub is tried again. At most 10 through the first half a minute, so that what
# was changed in a short cut goes within some 10 s of its end; then longer, for a Hub away for hours
AGAIN = (2, 3, 5, 10, 10, 15, 30, 60)
BUSY = 2            # seconds before trying again when another sync (the timer's, a typed one) holds the lock


def log(msg):
    print("hub live: " + msg, file=sys.stderr, flush=True)


class Syncer(threading.Thread):
    """Runs the syncs one at a time. request() during a sync runs one more after it, so a change made while one ran
    isn't left to the timer. One that didn't reach the Hub is tried again after AGAIN seconds, until one does."""

    def __init__(self, stop, run_sync):
        super().__init__(daemon=True)
        self.stop, self.run_sync = stop, run_sync
        self.want = threading.Event()
        self.busy = False
        self.count = 0      # syncs finished, for the tests
        self.fails = 0      # AGAIN's steps taken since the Hub was last reached
        self.again = None   # when the sync that didn't reach it is tried again (monotonic)

    def request(self):
        self.want.set()

    def due(self):
        return self.again is not None and time.monotonic() >= self.again

    def reached(self, there):
        if there:
            self.fails, self.again = 0, None
        elif self.again is None or self.due():
            # A change's own sync before the next try leaves it as it is: many changes in a short cut would else use up
            # the short steps
            self.again = time.monotonic() + AGAIN[min(self.fails, len(AGAIN) - 1)]
            self.fails += 1

    def run(self):
        while not self.stop.is_set():
            left = 1 if self.again is None else min(1, max(0, self.again - time.monotonic()))
            if not self.want.wait(left) and not self.due():
                continue
            self.want.clear()
            self.busy = True
            try:
                st = self.run_sync()
                # Out of reach is a status, not an exception (cli.run_sync)
                self.reached(not (isinstance(st, dict) and st.get("state") == "offline"))
                if isinstance(st, dict) and st.get("skipped"):      # a collection whose own sync ran meanwhile
                    self.stop.wait(BUSY)
                    self.want.set()
            except LookupError:
                log("not joined to a Hub any more: stopping")
                self.stop.set()
            except settings.Busy:
                time.sleep(BUSY)
                self.want.set()
            except Exception as e:      # a sync's bug must not end the service: the next change tries again
                log("sync failed: %r" % e)
                self.reached(True)      # no try of its own: one due and never cleared would start syncs without a pause
            finally:
                self.busy = False
                self.count += 1


def news(man, rule, changes):
    """The changes made elsewhere: not this computer's own writes (the manifest has their version already), and only
    files the collection takes."""
    out = []
    for c in changes:
        m = man.get(c["path"])
        if rule.accept(c["path"]) and not (m and m["v"] >= c["version"]):
            out.append(c)
    return out


class Listener(threading.Thread):
    """Holds a waiting changes request open for one collection and asks for a sync when another device changed it. No
    error ends it, as nothing would start it again before the service does: it is logged, and the Hub asked again."""

    def __init__(self, name, rule, syncer, stop, wait=WAIT):
        super().__init__(daemon=True)
        self.name, self.rule, self.syncer, self.stop, self.wait = name, rule, syncer, stop, wait
        self.fails = 0
        self.hub = None
        self.since, self.synced = 0, None       # the cursor to ask from, and the manifest's it was taken from
        self.quick = 0      # answers in a row that came at once, with nothing in them

    def pause(self, seconds):
        self.stop.wait(seconds)

    def close(self):
        if self.hub:
            self.hub.close()
            self.hub = None

    def run(self):
        while not self.stop.is_set():
            try:
                self.ask()
            except hubclient.Offline:
                self.close()
                self.quick = 0
                self.fails += 1
                self.pause(RETRY[min(self.fails, len(RETRY)) - 1])
            except Exception as e:
                # Another Hub at the address, an error, an answer that isn't the Hub's: the sync settles a new Hub and
                # reports an error
                log("%s: %s" % (self.name, trouble.why(e)))
                self.close()
                self.fails = len(RETRY)
                self.syncer.request()
                self.pause(RETRY[-1])
        self.close()

    def ask(self):
        """One waiting request, and a sync asked for when its answer has news."""
        cfg = settings.load_config()
        if not cfg:
            self.stop.set()
            return
        if self.hub is None or self.hub.url != cfg["url"]:
            self.close()
            self.hub = hubclient.Client(cfg["url"], cfg.get("server"), timeout=self.wait + SLACK)
            self.hub.url = cfg["url"]
        man = mf.Manifest(self.name)
        if man.cursor != self.synced:
            self.since = self.synced = man.cursor       # a sync moved on (or started over): ask from where it is
        start = time.monotonic()
        # After a failure, a request that answers at once: the Hub back in reach is a sync now, not after a wait
        wait = 0 if self.fails else self.wait
        d = self.hub.wait_changes(self.name, self.since, wait)
        came, cursor = d["changes"], d["cursor"]
        if self.fails:
            self.fails = 0
            self.syncer.request()       # back in reach: what this computer changed meanwhile goes now
        if news(man, self.rule, came):
            self.syncer.request()
        # Past what came, ours or not: a sync was asked for what wasn't ours, and pulls it from the manifest's cursor
        self.since = max(self.since, cursor)
        took = time.monotonic() - start
        # A Hub from before wait answers at once, every time: then ask no more often than WAIT. Once is a Hub
        # stopping (it answers its waiting requests as it goes), which the next request finds out.
        self.quick = self.quick + 1 if wait and not came and took < wait / 2 else 0
        if self.quick >= 2:
            self.pause(self.wait - took)


class Watch:
    """The apps' folders: a quiet burst of writes that leaves them different from the manifest asks for a sync. An error
    in one app's folder is logged and leaves the others watched: raised here, it would end the whole service."""

    def __init__(self, rules, syncer, stop):
        self.syncer, self.stop = syncer, stop
        self.watched = []       # (name, rule, watcher)
        self.dirty = 0          # when the last write came, 0 when there is none to look at
        for name, rule in rules.items():
            try:
                w = rule.watcher()
                if w is not None:
                    w.setup()
                    self.watched.append((name, rule, w))
            except Exception as e:
                log("%s: not watched, its changes go with the timer: %s" % (name, trouble.why(e)))

    def changed(self):
        """True when an app's files differ from what it last agreed on with the Hub."""
        for name, rule, _ in self.watched:
            try:
                if rule.waiting():
                    return True
                if not os.path.isdir(rule.root()):
                    continue        # the folder isn't there (yet): nothing to send, and the sync guards a lost one
                changed, gone = mf.Manifest(name).pending(mf.scan(rule.root(), rule.accept, name, rule.flat))
            except Exception as e:
                log("%s: %s" % (name, trouble.why(e)))
                return True         # perhaps: the sync finds out, and its status says what is wrong
            if changed or gone:
                return True
        return False

    def look(self):
        """Waits a moment for writes, and once a burst of them is over asks for a sync if one is needed."""
        timeout = QUIET if self.dirty else 1     # 1 s: to see `stop` when the Hub was left
        fds = [w.fd for _, _, w in self.watched]
        if fds:
            r = select.select(fds, [], [], timeout)[0]
        else:
            self.stop.wait(timeout)     # no app with a watch: the Hub's side alone
            r = []
        for _, _, w in self.watched:
            if w.fd in r and any(not name.startswith(".") for _, name, _ in w.events(0)):
                self.dirty = time.monotonic()
                w.setup()       # a list made: watch it too
        # A sync writes files too: look once it is over, when they match the manifest again
        if self.dirty and time.monotonic() - self.dirty >= QUIET and not self.syncer.busy:
            self.dirty = 0
            if self.changed():
                self.syncer.request()

    def run(self):
        while not self.stop.is_set():
            try:
                self.look()
            except Exception as e:
                log("watching the folders: %s" % trouble.why(e))
                self.stop.wait(RETRY[0])


def main(run_sync=None):
    if not settings.load_config():
        log("not joined to a Hub (nightdrive hub join URL)")
        return 0
    if run_sync is None:
        import cli
        run_sync = cli.run_sync
    stop = threading.Event()
    syncer = Syncer(stop, run_sync)
    syncer.start()
    syncer.request()        # once at the start: what changed while this wasn't running
    rules = apps.rules()
    for name, rule in rules.items():
        Listener(name, rule, syncer, stop).start()
    log("listening to %s" % ", ".join(rules))
    try:
        Watch(rules, syncer, stop).run()
    except KeyboardInterrupt:
        stop.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
