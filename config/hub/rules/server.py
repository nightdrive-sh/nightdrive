#!/usr/bin/env python3
"""nightdrive-hub-rules (#5733, plan #3779): on the Hub's machine, beside the Hub, what works with every computer off.
Now the reminders: one its computer hasn't told a minute past its time goes to that computer's phones, on Companion's
push route (phones.py: the relay notify.nightdrive.sh, end-to-end encrypted, signed with that computer's own key).

A client of the Hub like any computer, at the same address: it follows the collection `remind` (one waiting changes
request, as `hub live`) and keeps its files in memory only, so a restart reads them anew. due.py says which are due.

Telling one: the changes once more (a computer may have told or cancelled it this second), then its sent file is
written with no phone in it, the push goes, and the file gets the phones it reached. A sent file that can't be written
sends nothing: with the Hub's disk full, each round would otherwise send the same one again. A stop between the two
leaves it with no phone, and it goes again: twice at worst, never not at all.

Only the service that service.json names tells anything (--service, its id): one left on a machine the service has moved
from, or while `rules off` is on its way, would tell each reminder a second time.

It runs nothing and holds no secret of its own; the push keys are in the collection. python3-cryptography encrypts.

Usage: server.py --hub URL --hub-id ID --service ID
"""
import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, "../lib"))
sys.path.insert(2, os.path.join(HERE, "../../companion/lib"))
import client as hubclient  # noqa: E402
import due  # noqa: E402
import phones  # noqa: E402

NAME = "remind"
WAIT = 50                 # s the Hub holds a changes request (its most is 55: protocol.md)
SLACK = 15                # the connection's own timeout past that
RETRY = (2, 5, 15, 30, 60)     # s before an unreachable Hub is asked again, one step longer per failure
AGAIN = 60                # s before one that didn't go (the relay away, no phone yet) is tried again
SIZE = 64 << 10           # bytes: no file of the collection is near it, so a bigger one isn't read


def log(text):
    print(text, flush=True)


class Service:
    def __init__(self, url, server=None, me=None, send=None, clock=time.time, wait=WAIT):
        self.me, self.was = me, None    # its id; whether it was the one that tells, for the log
        self.hub = hubclient.Client(url, server, timeout=wait + SLACK)
        self.clock, self.wait = clock, wait
        self.cursor = 0
        self.files = {}         # path: the file's JSON
        self.versions = {}      # path: its version, a deleted one's too: what a write is made on
        self.fresh = True       # the Hub to be looked at first: at the start, and after it was out of reach
        self.unsaved = {}       # path: a sent file whose phones the Hub hasn't taken yet
        self.not_before = {}    # (host, id): when one that didn't go is tried again
        self.pushes = phones.Pushes(lambda: due.push_files(self.files), send, who="rules")

    # The collection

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

    # The reminders

    def mine(self):
        """The files, while service.json names this service; else none, so nothing is due and nothing stale."""
        s = self.files.get("service.json")
        yes = isinstance(s, dict) and bool(s.get("on")) and bool(self.me) and s.get("service") == self.me
        if yes != self.was:
            log("telling the reminders" if yes else "the reminders are another service's, or off: telling nothing")
            self.was = yes
        if not yes:
            self.unsaved.clear()
        return self.files if yes else {}

    def tell(self, host, rid, at, message):
        """One reminder to its computer's phones."""
        path = "sent/%s/%s.json" % (host, rid)
        self.not_before[(host, rid)] = self.clock() + AGAIN     # whatever stops this, not again at once
        if not self.pushes.devices(host):
            log("%s: no phone to tell of %s" % (host, rid))
            return
        sent = {"id": rid, "at": at, "sent": int(self.clock()), "to": []}
        self.write(path, sent)
        took = self.pushes.push(phones.content(phones.reminder(rid, message, host)), host)
        if not took:
            log("%s: %s didn't reach a phone; again in %d s" % (host, rid, AGAIN))
            return
        log("%s: %s told, %d s past its time" % (host, rid, self.clock() - at))
        del self.not_before[(host, rid)]
        # Known here even if the Hub doesn't take it now, and written as soon as it does
        self.files[path] = self.unsaved[path] = dict(sent, to=took)
        self.save()

    def save(self):
        for path, data in list(self.unsaved.items()):
            self.write(path, data)
            del self.unsaved[path]

    def round(self):
        """One look at the Hub, waiting for a change until the next reminder is due, and one due reminder told."""
        if self.fresh:
            self.look()
            self.follow()
        now = self.clock()
        ready, left = due.plan(self.mine(), now, self.not_before)
        self.save()
        self.follow(0 if ready else self.wait if left is None else max(0, min(self.wait, int(left) + 1)))
        now, files = self.clock(), self.mine()
        ready, _ = due.plan(files, now, self.not_before)
        if ready:
            self.tell(*ready[0])
        for path in due.stale(files, now):
            self.remove(path)
        gone = [k for k, t in self.not_before.items() if t < now - due.OLD]
        for k in gone:
            del self.not_before[k]

    def run(self, stop=lambda: False, pause=time.sleep):
        fails = 0
        while not stop():
            try:
                self.round()
                fails = 0
                continue
            except hubclient.Offline as e:
                why = str(e)
            except hubclient.ServerChanged as e:
                # Only the person says that the new one is theirs (#4348): `rules on` again, from a computer joined to it
                why = "%s: nightdrive hub setup … rules on again, from a computer that joined it" % e
            except (hubclient.HubError, OSError, KeyError, TypeError, ValueError) as e:
                why = repr(e)
            self.hub.close()
            self.fresh = True
            fails += 1
            if fails in (1, len(RETRY)):
                log("the Hub: %s" % why)
            pause(RETRY[min(fails, len(RETRY)) - 1])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--hub", required=True)
    ap.add_argument("--hub-id", required=True)
    ap.add_argument("--service", required=True)
    a = ap.parse_args(argv)
    log("following %s" % a.hub)
    Service(a.hub, a.hub_id, a.service).run()


if __name__ == "__main__":
    sys.exit(main())
