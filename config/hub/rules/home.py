#!/usr/bin/env python3
"""nightdrive-hub-home (#5735): the Hub's rules that need Home Assistant, in a service of their own on the Hub's machine,
as it alone has Home Assistant's token. rules_ha_setup.py puts it there: a system unit under a user of its own, its code
root's, so that nothing else run by the person who set it up reads the token or changes what it is used for.

One thread follows the Hub's collection (shelf.py), the other keeps Home Assistant's states for the entities the rules
name (ha.py; with none, no connection at all) and runs the rules (runner.py). It has no port and runs no command.

Only the service that service.json names (ha.service) runs anything: one left on a machine this has moved from, or while
`rules ha off` is on its way, would switch each device a second time.

Home Assistant away for QUIET s with rules waiting for its states is told on the phone, once until it is back.

Usage: home.py --hub URL --hub-id ID --service ID --ha URL      the token in $CREDENTIALS_DIRECTORY/ha-token
"""
import argparse
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
# In this order: both of the first two have a client.py, both of the middle two a presence.py
for n, d in enumerate(("../lib", "../../../plugins/home-assistant/lib", "../../companion/lib", "../../signals"), 1):
    sys.path.insert(n, os.path.join(HERE, d))
import ha  # noqa: E402
import runner  # noqa: E402
from shelf import WAIT, Shelf, log  # noqa: E402

QUIET = 15 * 60           # s: an update of Home Assistant's takes some minutes
RETRY = (5, 15, 30, 60)   # s before Home Assistant is tried again
REFUSED = 600             # s after it refused the token: a new one comes by the setup, not soon
CREDENTIAL = "ha-token"


class Service(Shelf):
    def __init__(self, url, server, me, home, send=None, clock=time.time, wait=WAIT):
        super().__init__(url, server, wait)
        self.me, self.home, self.was = me, home, None
        self.noted = Shelf(url, server, 0)      # the runner's own connection: this one waits on the Hub for most of the time
        self.runner = runner.Runner(self.noted.write, send, home, clock)
        self.away, self.told = time.monotonic(), False      # since when Home Assistant doesn't answer; whether it was told
        self.fails, self.again = 0, 0

    # The Hub

    def mine(self):
        at = self.service().get("ha")
        yes = isinstance(at, dict) and bool(self.me) and at.get("service") == self.me
        if yes != self.was:
            log("running the rules" if yes else "the rules are another service's, or off: running nothing")
            self.was = yes
        return self.files if yes else {}

    def round(self, wait=None):
        if self.fresh:
            self.look()
            self.follow()
        else:
            self.follow(self.wait if wait is None else wait)
        self.runner.give(self.mine())

    def strange(self):
        self.runner.give({})

    def left(self, why):
        self.runner.stop(why)

    # Home Assistant

    def turn(self):
        """What came from Home Assistant, waited for a moment, and what is due."""
        r = self.runner
        r.take_in()
        wants = r.entities()
        if not wants:
            self.home.close()
            r.lose()
            self.away, self.told, self.again = time.monotonic(), False, 0
            r.wait()
        elif self.home.conn or time.monotonic() >= self.again:
            self.watch(wants)
        else:
            r.wait(min(ha.POLL, max(0, self.again - time.monotonic())))
        r.tick()

    def watch(self, wants):
        had = bool(self.home.conn)
        try:
            if not self.home.conn:
                self.home.connect()
            rows = self.home.poll(wants)
        except ha.Failed as e:
            refused = isinstance(e, ha.Refused)
            if not self.fails:
                log(str(e))
            self.runner.lose(time.monotonic() - self.home.heard if had else 0)
            self.again = time.monotonic() + (REFUSED if refused else RETRY[min(self.fails, len(RETRY) - 1)])
            self.fails += 1
            if self.away is None:
                self.away = time.monotonic()
            if not self.told and (refused or time.monotonic() - self.away > QUIET):
                self.told = True
                self.runner.everyone("The Hub's rules don't get Home Assistant", str(e))
            return
        if self.home.known:
            if self.away is not None:
                log("Home Assistant answers: %d entities" % len(wants))
            self.fails, self.away, self.told = 0, None, False
            if rows or self.runner.lost is not None:
                self.runner.came(rows)


def token():
    with open(os.path.join(os.environ["CREDENTIALS_DIRECTORY"], CREDENTIAL)) as f:
        return f.read().strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for name in ("--hub", "--hub-id", "--service", "--ha"):
        ap.add_argument(name, required=True)
    a = ap.parse_args(argv)
    if not ha.allowed(a.ha):
        ap.error("--ha: an http or https address")
    log("following %s, Home Assistant at %s" % (a.hub, a.ha))
    s = Service(a.hub, a.hub_id, a.service, ha.Home(a.ha, token()))

    def follow():
        try:
            s.keep(s.round, lambda: False, time.sleep)
        finally:            # a fault keep doesn't know: systemd starts the service again, rather than old rules going on
            os._exit(1)
    threading.Thread(target=follow, daemon=True).start()
    s.runner.run(s.turn)


if __name__ == "__main__":
    sys.exit(main())
