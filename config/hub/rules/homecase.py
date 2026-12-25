"""What the tests of the Hub's Home Assistant rules share (home_test.py, home_away_test.py; #5735): a computer that makes
its rules with the real commands and syncs them to the Hub in memory, then is left out, and the service with a made-up
Home Assistant (fakehome.py) and a relay that notes what it is sent. The clock is the test's.
"""
import datetime
import json
import os
import subprocess
import sys
import time
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rulescase import REPO, Case  # noqa: E402  first: it puts phones.py on the path
sys.path.insert(1, os.path.join(REPO, "plugins/home-assistant/lib"))
import fakehome  # noqa: E402
import ha  # noqa: E402
import home  # noqa: E402

RULES = os.path.join(REPO, "config/hypr/scripts/rules")
HA = "40e5e41ce"
ZONE = "Asia/Tokyo"       # the computer's, which the machine the tests run on is hardly ever in
HOUSE = {"light.hall": {"state": "off", "attributes": {"friendly_name": "Hall"}},
         "binary_sensor.door": {"state": "off", "attributes": {"friendly_name": "Front door", "device_class": "door"}},
         "sun.sun": {"state": "above_horizon", "attributes": {}},
         "lock.front": {"state": "locked", "attributes": {"friendly_name": "Front lock"}},
         "switch.heater": {"state": "unavailable", "attributes": {"friendly_name": "Heater"}},
         "input_boolean.someone_home": {"state": "on", "attributes": {}},
         "scene.evening": {"state": "unknown", "attributes": {"friendly_name": "Evening", "entity_id": ["light.hall"]}},
         "scene.leaving": {"state": "unknown", "attributes": {"friendly_name": "Leaving", "entity_id": ["lock.front"]}}}


def light(state="on", eid="light.hall"):
    return ["--tool", "home_assistant_set", "--args", json.dumps({"entity": eid, "state": state})]


class HomeCase(Case):
    def setUp(self):
        super().setUp()
        self.house = fakehome.FakeHome(HOUSE)
        self.house.clock = lambda: self.now         # the test's, as the service's
        self.addCleanup(self.house.stop)
        self.a.env["TZ"] = ZONE
        service = dict(self.a.folder("service.json") or {}, on=True, hub=self.hub.mem.server_id, service="5e41ce",
                       rules=1, ha={"service": HA}, setup={"where": "jari@hub"})
        self.a.put("service.json", service)
        # Home Assistant's tools are there where its plugin is on
        state = os.path.join(self.a.home, ".local/state/nightdrive/plugins.d")
        os.makedirs(state)
        with open(os.path.join(state, "active"), "w") as f:
            f.write("home-assistant\t%s\n" % os.path.join(REPO, "plugins/home-assistant"))
        self.a.only()
        self.waits = []
        self.home = self.start()

    def start(self, me=HA, token=fakehome.fake_ha.TOKEN):
        s = home.Service(self.hub.url, self.hub.mem.server_id, me, ha.Home(self.house.url, token, self.waits.append),
                         self.relay, clock=lambda: self.now, wait=0)
        s.runner.pushes.key = lambda pem: pem
        s.runner.wait = lambda most=0: None
        self.addCleanup(s.hub.close)
        self.addCleanup(s.noted.hub.close)
        self.addCleanup(s.home.close)
        return s

    def rules(self, *args, code=0):
        r = subprocess.run([sys.executable, "-I", RULES, *args], env=self.a.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(code, r.returncode, r.stdout + r.stderr)
        return json.loads(r.stdout) if "--json" in args and not code else r.stdout + r.stderr

    def add(self, *args):
        r = self.rules("add", *args, "--hub", "--json")
        self.a.only()
        return r

    def on_hub_now(self, rid, **changes):
        """A rule's file on the Hub, changed there by hand: what a computer wouldn't have sent."""
        path = "rules/%s/%s.json" % (self.host, rid)
        self.svc.follow()
        self.svc.write(path, dict(self.svc.files[path], **changes))

    def go(self, seconds=0, until=None):
        """The service's turns, until something is so (2 s at most) or a few with nothing."""
        self.now += seconds
        self.home.round(0)
        end = time.monotonic() + (5 if until else 0.15)
        ha.POLL = 0.05
        if self.home.home.conn:
            self.home.home.conn.settimeout(0.05)
        while time.monotonic() < end:
            self.home.turn()
            if until and until():
                return
        self.assertIsNone(until, "it didn't come")

    def told(self):
        return [(d["title"], d["body"]) for _, d in self.relay.sent]

    def at(self, minutes=1):
        """A time of day `minutes` ahead where the computer is, and the clock put a second before it."""
        t = (int(time.time()) // 60 + minutes) * 60
        self.now = t - 1
        return datetime.datetime.fromtimestamp(t, zoneinfo.ZoneInfo(ZONE)).strftime("%H:%M")
