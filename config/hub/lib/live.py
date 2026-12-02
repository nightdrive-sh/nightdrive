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
what waited meanwhile. The timer (nightdrive-hub-sync.timer) stays as the fallback. Runs as nightdrive-hub-live.service,
on and off with the timer (cli.timer); it ends by itself when this computer leaves the Hub.
"""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apps  # noqa: E402
import client as hubclient  # noqa: E402
import manifest as mf  # noqa: E402
import settings  # noqa: E402

QUIET = 0.5         # seconds without writes before a burst in an app's folder is looked at
WAIT = 50           # seconds the Hub holds a changes request (its most is 55: protocol.md)
SLACK = 15          # the request's own timeout is WAIT + SLACK: the Hub answers at WAIT, a lost connection fails
RETRY = (2, 5, 15, 30, 60)      # seconds before trying an unreachable Hub again, one step longer per failure
BUSY = 2            # seconds before trying again when another sync (the timer's, a typed one) holds the lock


def log(msg):
    print("hub live: " + msg, file=sys.stderr, flush=True)


class Syncer(threading.Thread):
    """Runs the syncs one at a time. request() during a sync runs one more after it, so a change made while one ran
    isn't left to the timer."""

    def __init__(self, stop, run_sync):
        super().__init__(daemon=True)
        self.stop, self.run_sync = stop, run_sync
        self.want = threading.Event()
        self.busy = False
        self.count = 0      # syncs finished, for the tests

    def request(self):
        self.want.set()

    def run(self):
        while not self.stop.is_set():
            if not self.want.wait(1):
                continue
            self.want.clear()
            self.busy = True
            try:
                self.run_sync()
            except LookupError:
                log("not joined to a Hub any more: stopping")
                self.stop.set()
            except settings.Busy:
                time.sleep(BUSY)
                self.want.set()
            except Exception as e:      # a sync's bug must not end the service: the next change tries again
                log("sync failed: %r" % e)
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
    """Holds a waiting changes request open for one collection and asks for a sync when another device changed it."""

    def __init__(self, name, rule, syncer, stop, wait=WAIT):
        super().__init__(daemon=True)
        self.name, self.rule, self.syncer, self.stop, self.wait = name, rule, syncer, stop, wait
        self.fails = 0

    def pause(self, seconds):
        self.stop.wait(seconds)

    def run(self):
        hub, since, synced, quick = None, 0, None, 0
        while not self.stop.is_set():
            cfg = settings.load_config()
            if not cfg:
                self.stop.set()
                return
            if hub is None or hub.url != cfg["url"]:
                if hub:
                    hub.close()
                hub = hubclient.Client(cfg["url"], cfg.get("server"), timeout=self.wait + SLACK)
                hub.url = cfg["url"]
            man = mf.Manifest(self.name)
            if man.cursor != synced:
                since = synced = man.cursor     # a sync moved on (or started over): ask from where it is
            start = time.monotonic()
            # After a failure, a request that answers at once: the Hub back in reach is a sync now, not after a wait
            wait = 0 if self.fails else self.wait
            try:
                d = hub.wait_changes(self.name, since, wait)
            except hubclient.Offline:
                hub.close()
                quick = 0
                self.fails += 1
                self.pause(RETRY[min(self.fails, len(RETRY)) - 1])
                continue
            except (hubclient.ServerChanged, hubclient.HubError) as e:
                # Another Hub at the address, or an error: the sync settles a new Hub and reports an error
                log("%s: %s" % (self.name, e))
                hub.close()
                hub = None
                self.fails = len(RETRY)
                self.syncer.request()
                self.pause(RETRY[-1])
                continue
            if self.fails:
                self.fails = 0
                self.syncer.request()       # back in reach: what this computer changed meanwhile goes now
            if news(man, self.rule, d["changes"]):
                self.syncer.request()
            # Past what came, ours or not: a sync was asked for what wasn't ours, and pulls it from the manifest's cursor
            since = max(since, d["cursor"])
            took = time.monotonic() - start
            # A Hub from before wait answers at once, every time: then ask no more often than WAIT. Once is a Hub
            # stopping (it answers its waiting requests as it goes), which the next request finds out.
            quick = quick + 1 if wait and not d["changes"] and took < wait / 2 else 0
            if quick >= 2:
                self.pause(self.wait - took)
        if hub:
            hub.close()


class Watch:
    """The apps' folders: a quiet burst of writes that leaves them different from the manifest asks for a sync."""

    def __init__(self, rules, syncer, stop):
        self.syncer, self.stop = syncer, stop
        self.watched = []       # (name, rule, watcher)
        for name, rule in rules.items():
            w = rule.watcher()
            if w is not None:
                w.setup()
                self.watched.append((name, rule, w))

    def changed(self):
        """True when an app's files differ from what it last agreed on with the Hub."""
        for name, rule, _ in self.watched:
            if not os.path.isdir(rule.root()):
                continue        # the folder isn't there (yet): nothing to send, and the sync guards a lost one
            changed, gone = mf.Manifest(name).pending(mf.scan(rule.root(), rule.accept, name))
            if changed or gone:
                return True
        return False

    def run(self):
        import select
        dirty = 0       # when the last write came, 0 when there is none to look at
        while not self.stop.is_set():
            timeout = QUIET if dirty else 1     # 1 s: to see `stop` when the Hub was left
            fds = [w.fd for _, _, w in self.watched]
            if fds:
                r = select.select(fds, [], [], timeout)[0]
            else:
                self.stop.wait(timeout)     # no app with a watch: the Hub's side alone
                r = []
            for _, _, w in self.watched:
                if w.fd in r and any(not name.startswith(".") for _, name, _ in w.events(0)):
                    dirty = time.monotonic()
                    w.setup()       # a list made: watch it too (setup only adds)
            # A sync writes files too: look once it is over, when they match the manifest again
            if dirty and time.monotonic() - dirty >= QUIET and not self.syncer.busy:
                dirty = 0
                if self.changed():
                    self.syncer.request()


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
