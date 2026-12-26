#!/usr/bin/env python3
"""nightdrive-hub-rules (#5733, plan #3779): on the Hub's machine, beside the Hub, what works with every computer off.
- The reminders: one its computer hasn't told a minute past its time, or past the phone's word of coming to the
  location it waits for (crossings.py, #5736), goes to that computer's phones, on Companion's
  push route (phones.py: the relay notify.nightdrive.sh, end-to-end encrypted, signed with that computer's own key).
- The rules marked for the Hub that need no Home Assistant (#5735): a time or a location and a notification, on a thread of their own
  (runner.py). The others are home.py's, which has its token.

A client of the Hub like any computer, at the same address: it follows the collection `remind` (one waiting changes
request, as `hub live`) and keeps its files in memory only (shelf.py). due.py says which reminders are due.

Telling one: the changes once more (a computer may have told or cancelled it this second), then its sent file is
written with no phone in it, the push goes, and the file gets the phones it reached. A sent file that can't be written
sends nothing: with the Hub's disk full, each round would otherwise send the same one again. A stop between the two
leaves it with no phone, and it goes again: twice at worst, never not at all.

Only the service that service.json names tells anything (--service, its id): one left on a machine the service has moved
from, or while `rules off` is on its way, would tell each reminder a second time.

It runs no command and holds no secret of its own; the push keys are in the collection. python3-cryptography encrypts.

Usage: server.py --hub URL --hub-id ID --service ID
"""
import argparse
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
for n, d in enumerate(("../lib", "../../companion/lib", "../../signals"), 1):
    sys.path.insert(n, os.path.join(HERE, d))
import client as hubclient  # noqa: E402,F401
import due  # noqa: E402
import phones  # noqa: E402
import runner  # noqa: E402
from shelf import NAME, RETRY, WAIT, Shelf, log  # noqa: E402,F401

AGAIN = 60                # s before one that didn't go (the relay away, no phone yet) is tried again


class Service(Shelf):
    def __init__(self, url, server=None, me=None, send=None, clock=time.time, wait=WAIT):
        super().__init__(url, server, wait)
        self.me, self.was = me, None    # its id; whether it was the one that tells, for the log
        self.clock = clock
        self.unsaved = {}       # path: a sent file whose phones the Hub hasn't taken yet
        self.not_before = {}    # (host, id): when one that didn't go is tried again
        self.seen = {}          # when each crossing a reminder waits for was first seen (due.plan)
        self.pushes = phones.Pushes(lambda: due.push_files(self.files), send, who="rules")
        self.noted = Shelf(url, server, 0)      # the runner's own connection: this one waits on the Hub for most of the time
        self.runner = runner.Runner(self.noted.write, send, clock=clock)

    # The reminders

    def mine(self):
        """The files, while service.json names this service; else none, so nothing is due and nothing stale."""
        yes = bool(self.me) and self.service().get("service") == self.me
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
        ready, left = due.plan(self.mine(), now, self.not_before, self.seen)
        self.save()
        self.follow(0 if ready else self.wait if left is None else max(0, min(self.wait, int(left) + 1)))
        now, files = self.clock(), self.mine()
        ready, _ = due.plan(files, now, self.not_before, self.seen)
        if ready:
            self.tell(*ready[0])
        self.runner.give(files)
        for path in due.stale(files, now) + runner.stale(files):
            self.remove(path)
        gone = [k for k, t in self.not_before.items() if t < now - due.OLD]
        for k in gone:
            del self.not_before[k]

    def run(self, stop=lambda: False, pause=time.sleep):
        self.keep(self.round, stop, pause)

    def strange(self):
        self.runner.give({})

    def left(self, why):
        self.runner.stop(why)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--hub", required=True)
    ap.add_argument("--hub-id", required=True)
    ap.add_argument("--service", required=True)
    a = ap.parse_args(argv)
    log("following %s" % a.hub)
    s = Service(a.hub, a.hub_id, a.service)
    threading.Thread(target=s.runner.run, daemon=True).start()
    s.run()


if __name__ == "__main__":
    sys.exit(main())
