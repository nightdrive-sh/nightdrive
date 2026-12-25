"""What the tests of the Hub's rule runner share (runner_test.py, runner_doubt_test.py; #5735): a runner.py with a clock of the test's,
a relay that notes what it is sent, a house that notes what it is told to do, and files in place of the Hub's.
"""
import datetime
import os
import sys
import unittest
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rulescase import Relay, server  # noqa: E402  first: it puts phones.py on the path
import runner  # noqa: E402

T = "home_assistant.state"
PHONE = {"key": "PEM", "subs": {"phone": {"endpoint": "https://notify.nightdrive.sh/a", "at": 1}}}
DOOR = [{"field": "entity", "op": "eq", "value": "binary_sensor.door"}, {"field": "state", "op": "eq", "value": "on"}]
NOTIFY = {"type": "notify", "title": "Door {state}"}
LIGHT = {"type": "tool", "tool": "home_assistant_set", "args": {"entity": "light.hall", "state": "on"}}


def ts(*a, zone="Europe/Helsinki"):
    return datetime.datetime(*a, tzinfo=zoneinfo.ZoneInfo(zone)).timestamp()


class House:
    def __init__(self):
        self.done = []

    def act(self, a):
        self.done.append(a["args"]["state"])


class RunnerCase(unittest.TestCase):
    def runner(self, *rules, home=None, now=None, ran=None):
        self.now, self.wrote, self.relay = now or ts(2026, 12, 25, 21, 59), {}, Relay()
        self.offline = False

        def write(path, data):
            if self.offline:
                raise server.hubclient.Offline("no Hub")
            self.wrote[path] = data
        r = runner.Runner(write, self.relay, home, lambda: self.now)
        r.pushes.key = lambda pem: pem
        self.files = {"push/a.json": PHONE, **(ran or {})}
        for i, rule in enumerate(rules):
            self.files["rules/a/r%d.json" % i] = {"id": "r%d" % i, "hub": True, "created": 1, "zone": "Europe/Helsinki",
                                                  **rule}
        r.load(self.files)
        return r

    def at(self, r, seconds):
        self.now += seconds
        r.tick()

    def titles(self):
        return [d["title"] for _, d in self.relay.sent]

    def came(self, r, state, eid="binary_sensor.door", since=None):
        r.came([(eid, state, "Door", since)])
