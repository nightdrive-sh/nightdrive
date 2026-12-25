"""The Hub's collection `remind` as its services on the Hub's machine keep it (#5733, #5735): in memory only, so a restart
reads it anew. server.py (the reminders, and the rules without Home Assistant) and home.py (the rules with it) each
follow it as a client of the Hub like any computer.
"""
import hashlib
import json
import time

import client as hubclient

NAME = "remind"
WAIT = 50                 # s the Hub holds a changes request (its most is 55: protocol.md)
SLACK = 15                # the connection's own timeout past that
RETRY = (2, 5, 15, 30, 60)     # s before an unreachable Hub is asked again, one step longer per failure
LEFT = 3600               # s without the Hub until its rules stop: it may have moved to another machine (left)
SIZE = 64 << 10           # bytes: no file of the collection is near it, so a bigger one isn't read


def log(text):
    print(text, flush=True)


class Shelf:
    def __init__(self, url, server=None, wait=WAIT):
        self.hub = hubclient.Client(url, server, timeout=wait + SLACK)
        self.wait = wait
        self.cursor = 0
        self.files = {}         # path: the file's JSON
        self.versions = {}      # path: its version, a deleted one's too: what a write is made on
        self.fresh = True       # the Hub to be looked at first: at the start, and after it was out of reach

    def look(self):
        """Whose Hub it is (the id given, or ServerChanged), and one put back by hand from an older copy (the same id, its
        newest version before one seen here): read anew."""
        self.hub.info()
        if self.hub.collections().get(NAME, 0) < self.cursor:
            log("the Hub went back: reading it anew")
            self.cursor, self.files, self.versions = 0, {}, {}
        self.fresh = False

    def follow(self, wait=0):
        """The changes since the last look, the Hub holding the request up to `wait` seconds until there are some →
        whether anything changed."""
        news = False
        while True:
            d = self.hub.wait_changes(NAME, self.cursor, wait)
            for c in d["changes"]:
                self.take(c)
                news = True
            self.cursor = max(self.cursor, d["cursor"])
            if not d.get("more"):
                return news
            wait = 0

    def take(self, c):
        """One change. Its version is noted only once its content is here: a connection that broke off in between has the
        same change asked for again."""
        path, version, data = c["path"], c["version"], None
        if version <= self.versions.get(path, 0):
            return              # this service's own write
        if not c["deleted"] and c.get("size", 0) <= SIZE:
            try:
                st = self.hub.get(NAME, path)
                if not st.deleted and st.version:
                    version, data = st.version, json.loads(st.body)
            except hubclient.HubError as e:
                if e.code != "damaged":
                    raise
                log("%s: %s" % (path, e))      # lost there: the computer sends it again, as a new version
            except (ValueError, RecursionError):        # RecursionError: nested too deep. Read again it would be the same
                log("%s isn't JSON" % path)
        self.versions[path] = version
        self.files.pop(path, None)
        if data is not None:
            self.files[path] = data

    def write(self, path, data):
        """data as path, on the version this service knows. A Conflict is someone else's file in its place: taken as it
        is, and written over, as only this service writes there."""
        body = (json.dumps(data, indent=1, sort_keys=True) + "\n").encode()
        for _ in range(2):
            try:
                r = self.hub.put(NAME, path, body, self.versions.get(path, 0), hashlib.sha256(body).hexdigest())
            except hubclient.Conflict as e:
                self.versions[path] = e.state.version
                continue
            self.versions[path], self.files[path] = r["version"], data
            return
        raise hubclient.HubError(409, "conflict", "%s keeps changing" % path)

    def remove(self, path):
        try:
            r = self.hub.delete(NAME, path, self.versions.get(path, 0))
        except hubclient.Conflict:
            return              # changed since: its change comes with the next look
        self.files.pop(path, None)
        if r:
            self.versions[path] = r["version"]

    def service(self):
        """service.json as the setups wrote it, {} without one or with its word off."""
        s = self.files.get("service.json")
        return s if isinstance(s, dict) and s.get("on") else {}

    def strange(self):
        """Another Hub answers at the address."""

    def left(self, why):
        """No Hub has answered for LEFT s: it may have moved, and a service left behind would do everything twice."""

    def keep(self, step, stop, pause):
        """step() over and over, a Hub out of reach or another one waited out between."""
        fails, last = 0, time.monotonic()
        while not stop():
            try:
                step()
                fails, last = 0, time.monotonic()
                continue
            except hubclient.Offline as e:
                why = str(e)
            except hubclient.ServerChanged as e:
                # Only the person says that the new one is theirs (#4348): `rules on` again, from a computer joined to it
                why = "%s: nightdrive hub setup … rules on again, from a computer that joined it" % e
                self.strange()
            except (hubclient.HubError, OSError, KeyError, TypeError, ValueError) as e:
                why = repr(e)
            self.hub.close()
            self.fresh = True
            fails += 1
            if last is not None and time.monotonic() - last > LEFT:
                log("the Hub has been away for an hour: the rules stop until it answers")
                self.left("It hasn't answered the machine they run on for an hour. They go on when it does.")
                last = None
            if fails in (1, len(RETRY)):
                log("the Hub: %s" % why)
            pause(RETRY[min(fails, len(RETRY)) - 1])
