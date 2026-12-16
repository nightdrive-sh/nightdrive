"""The bar's watcher (#5280, watch.py) on testnet.py's Ergo and soju: what was unseen before it started (a mention, a
private line), what comes while it runs, and both cleared once read on another client (soju's read marker), the bar
told each time the dot changes. Made-up nicks on loopback networks only.

Skips itself where soju or Ergo isn't built (CI): plugins/chat/backend/build-poc.sh builds them.
"""

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import history  # noqa: E402
import ircclient  # noqa: E402
import testnet  # noqa: E402
from chatd_test import read_until, rnd, say  # noqa: E402
import watch  # noqa: E402
from unseen import Conversation  # noqa: E402
from watch import Watcher  # noqa: E402

WHY = testnet.available()


def stamp(offset=0.0):
    t = time.time() + offset
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int(t * 1000) % 1000:03d}Z"


@unittest.skipUnless(not WHY, WHY)
class WatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = testnet.TestNet().start()
        cls.tmp = tempfile.mkdtemp(prefix="watch-test-")

    @classmethod
    def tearDownClass(cls):
        cls.net.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.user = self.net.add_user(rnd("w"))
        self.me = rnd("aur")
        self.home = os.path.join(self.tmp, self.user)
        os.makedirs(self.home)
        with open(os.path.join(self.home, "state.json"), "w") as f:
            json.dump({"nick": self.me, "closed": {}}, f)
        self.out = os.path.join(self.home, "unseen.json")
        b = ircclient.Bouncer(self.net.addr, self.user, self.net.password)
        self.nid = b.add_network(**self.net.network("TestA"), nickname=self.me)
        for _ in range(100):        # connected upstream, so the join reaches Ergo
            if next(n for n in b.networks() if n["id"] == self.nid).get("state") == "connected":
                break
            time.sleep(0.1)
        b.close()
        # The window's own client: joins, and later reads (moves the markers) as the user opens the conversations
        self.window = ircclient.Session(self.net.addr, self.user, self.net.password, self.nid, nick=self.me)
        self.window.join("#room")
        # Read before the join, as the window has it on opening the channel. A marker of this computer's clock at the
        # very moment the lines come could land on one of them (soju's lines carry their own time): 5 s before
        self.window.mark_read("#room", stamp(-5))
        self.other = testnet.direct(self.net.ports["TestA"], rnd("otso"))

    def tearDown(self):
        self.window.close()
        self.other.close()
        if getattr(self, "w", None):
            self.w.stop.set()
            self.thread.join(10)

    def start(self):
        self.refreshed = []
        known = {"TestA": {"name": "Test A"}}
        self.w = Watcher(self.home, known, self.out, self.net.addr, self.user, self.net.password,
                         refresh=lambda: self.refreshed.append(self.doc()["unseen"]))
        self.thread = threading.Thread(target=self.w.run, daemon=True)
        self.thread.start()

    def doc(self):
        try:
            with open(self.out) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def wait(self, pred, what):
        end = time.monotonic() + 15
        while time.monotonic() < end:
            d = self.doc()
            if d.get("state") and pred(d):
                return d
            time.sleep(0.1)
        self.fail(f"{what}: {json.dumps(self.doc(), indent=1)}")

    def row(self, d, target):
        return next((r for r in d["conversations"] if r["target"].lower() == target.lower()), None)

    def test_unseen_before_and_after_start_and_seen_elsewhere(self):
        o = self.other
        say(o, "JOIN #room")
        read_until(o, "366")
        say(o, "PRIVMSG #room :hello everyone")
        say(o, f"PRIVMSG #room :{self.me}: are you there?")
        say(o, f"PRIVMSG {self.me} :psst")
        time.sleep(0.5)                 # stored in soju before the watcher reads its history
        self.start()
        d = self.wait(lambda d: d["state"] == "ok" and d["unseen"] == 2, "a mention and a private line unseen")
        room = self.row(d, "#room")
        self.assertEqual((room["unseen"], room["unread"], room["private"], room["network_name"]), (1, 2, False, "Test A"))
        person = next(r for r in d["conversations"] if r["private"])
        self.assertEqual(person["unseen"], 1)
        self.assertEqual(d["conversations"][0]["target"], "#room")      # channels first

        # Live: another mention while it runs; an ordinary line only adds to unread
        say(o, f"PRIVMSG #room :{self.me}, one more")
        say(o, "PRIVMSG #room :nothing for you")
        d = self.wait(lambda d: d["unseen"] == 3 and self.row(d, "#room")["unread"] == 4, "a live mention")

        # Read in the window (another client): soju tells the watcher, and the dot goes
        self.window.mark_read("#room", stamp(1))
        d = self.wait(lambda d: d["unseen"] == 1, "the channel seen elsewhere")
        self.assertEqual(self.row(d, "#room")["unread"], 0)
        self.window.mark_read(person["target"], stamp(1))
        d = self.wait(lambda d: d["unseen"] == 0, "the person seen elsewhere")
        self.assertEqual(self.refreshed[-1], 0)          # the bar was told as the dot went
        self.assertIn(2, self.refreshed)

    def test_a_busy_channels_newest_lines_are_read(self):
        """More lines after the marker than it reads (history.CAP): the newest, where the mention is, not the oldest."""
        o = self.other
        say(o, "JOIN #room")
        read_until(o, "366")
        for i in range(60):
            say(o, f"PRIVMSG #room :line {i}")
        say(o, f"PRIVMSG #room :{self.me}: the last one")
        time.sleep(1.0)
        with mock.patch.object(history, "CAP", 20), mock.patch.object(history, "PAGE", 10):
            self.start()
            d = self.wait(lambda d: d["state"] == "ok" and self.row(d, "#room"), "the channel read")
            self.assertEqual(self.row(d, "#room")["unseen"], 1)

    def test_a_network_gone_meanwhile_takes_its_rows(self):
        """Removed while the watcher was away (on another computer): its rows and dot don't stay for good."""
        with open(self.out, "w") as f:
            json.dump({"conversations": [{"network": "gone", "target": "#old", "private": False, "unseen": 3,
                                          "unread": 3, "latest": ""}]}, f)
        self.start()
        d = self.wait(lambda d: d["state"] == "ok" and self.row(d, "#room"), "connected and read")
        self.assertEqual((d["unseen"], [r["network"] for r in d["conversations"]]), (0, ["TestA"]))

    def test_off_keeps_what_waited_and_stopped(self):
        """With soju stopped (after a restart, until Chat opens), what the file had stays, dot and all."""
        with open(self.out, "w") as f:
            json.dump({"conversations": [{"network": "TestA", "target": "otso", "private": True, "unseen": 1,
                                          "unread": 1, "latest": stamp()}]}, f)
        w = Watcher(self.home, {}, self.out, refresh=lambda: None)        # no soju of its own in this home
        def off():
            raise watch.Off()
        w.soju = off
        t = threading.Thread(target=w.run, daemon=True)
        t.start()
        d = self.wait(lambda d: d["state"] == "off", "off without soju")
        self.assertEqual((d["unseen"], d["conversations"][0]["target"]), (1, "otso"))
        w.stopped()
        t.join(15)
        self.assertEqual((self.doc()["state"], self.doc()["unseen"]), ("stopped", 1))


class WithoutSojuTest(unittest.TestCase):
    """What needs no network (runs in CI too)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = os.path.join(tmp.name, "unseen.json")
        self.w = Watcher(tmp.name, {}, self.out, refresh=lambda: None)

    def test_a_row_it_cant_read_is_left_out(self):
        with open(self.out, "w") as f:
            json.dump({"conversations": [{"target": "#a", "private": False}, [1], {"network": ["x"], "target": "#b",
                       "private": False}, {"network": "n", "target": "#c", "private": False, "unseen": 1}]}, f)
        self.w.seed()
        self.assertEqual([(k, list(v)) for k, v in self.w.convs.items()], [("n", ["#c"])])

    def test_a_network_thread_left_behind_changes_nothing(self):
        """After a switch to another soju (a Hub came or went) the old thread may still finish its reading: the
        network's id is the new soju's too, but what it read isn't."""
        self.w.netinfo = {"1": {"name": "libera"}}
        old, new = watch.Net(self.w, "1", None), watch.Net(self.w, "1", None)
        self.w.nets = {"1": new}
        self.w.put(new, {"#new": Conversation("#new", True)})
        self.w.put(old, {"#old": Conversation("#old", True)})
        self.assertFalse(self.w.line(old, "otso", False, "t", "otso", "hi", "", ("me",)))
        self.w.joined(old, "#old2", True)
        self.assertEqual(list(self.w.convs["libera"]), ["#new"])


if __name__ == "__main__":
    unittest.main()
