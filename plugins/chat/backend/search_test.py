#!/usr/bin/env python3
"""A channel's messages searched (#5534), against testnet.py's soju and Ergo: 300 lines in a made-up channel, a word
in an old one the window never loaded and in two recent ones. `search` finds all three, newest first, with who and
when; `around` brings the old one with every line between it and the window's oldest, so the history stays whole; and
`chat search --json` finds the same from a terminal. search.py's paging without a network too.

The network part skips itself where soju or Ergo isn't built (CI): plugins/chat/backend/build-poc.sh builds them.
"""

import json
import os
import subprocess
import sys
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import history  # noqa: E402
import search  # noqa: E402
import testnet  # noqa: E402
from chatd_test import Base, Chatd, rnd, say  # noqa: E402
from history_test import FakeNet, FakeSess  # noqa: E402

WHY = testnet.available()
LINES = 300
OLD = 7                     # the old line with the word: far before the latest page
WORD = "kumquat"


class Sess(FakeSess):
    """history_test's made-up lines with soju's CHATHISTORY BETWEEN too, as _batch gives them."""

    def _batch(self, line, kind):
        if " BETWEEN " not in line:
            return super()._batch(line, kind)
        _, _, _, start, until, n = line.split()
        start, until = start.removeprefix("timestamp="), until.removeprefix("timestamp=")
        return [m for m in self.msgs if start < m.tags["time"] < until][:int(n)]


def fake(count):
    net = FakeNet(count)
    net.sess = Sess(net.sess.msgs)
    return net


class HelpersTest(unittest.TestCase):
    def test_between_pages_up_to_the_window(self):
        net = fake(450)
        got = search.between(net, "#x", net.stamp(10), net.stamp(400))
        # up to the window's oldest millisecond, which the window may not have whole: its own lines go by their id
        self.assertEqual([str(i) for i in range(11, 401)], [ln["id"] for ln in got])

    def test_around_puts_the_hit_with_the_page_before_it(self):
        net = fake(450)
        search.around(net, "#x", net.stamp(300), net.stamp(400))
        event, kw = net.told[-1]
        self.assertEqual("around", event)
        ids = [ln["id"] for ln in kw["lines"]]
        self.assertEqual([str(i) for i in range(300 - history.PAGE + 1, 401)], ids)
        self.assertEqual((True, net.stamp(300 - history.PAGE + 1)), (kw["more"], kw["edge"]))

    def test_a_millisecond_shared_across_pages(self):
        """A burst in one millisecond across a page's end, and in the window's oldest millisecond: none of it lost."""
        net = fake(250)
        for i in range(108, 113):         # the first page (from 11) ends at 110
            net.sess.msgs[i].tags["time"] = net.stamp(108)
        for i in range(200, 204):
            net.sess.msgs[i].tags["time"] = net.stamp(200)
        got = search.between(net, "#x", net.stamp(10), net.stamp(200))
        self.assertEqual([str(i) for i in range(11, 204)], [ln["id"] for ln in got])

    def test_a_terminal_search_never_shows_nickserv(self):
        sess = types.SimpleNamespace(isupport={}, nick="me")
        net = search._Net(sess)
        msg = lambda nick, to, text, cmd="PRIVMSG": types.SimpleNamespace(   # noqa: E731
            command=cmd, nick=nick, params=[to, text], tags={"time": "t", "msgid": "1"})
        self.assertIsNone(net.line(msg("me", "NickServ", "REGISTER hunter2 a@example.org"), sess))
        self.assertIsNone(net.line(msg("NickServ", "me", "Account created"), sess))
        self.assertIsNone(net.line(msg("", "me", "*** server notice", "NOTICE"), sess))
        self.assertEqual(("otso", "action", "waves"), tuple(net.line(msg("otso", "me", "\x01ACTION waves\x01"), sess)[k]
                                                         for k in ("target", "kind", "text")))
        self.assertEqual("#x", net.line(msg("otso", "#x", "\x02bold\x02 hi"), sess)["target"])

    def test_too_far_back_is_told(self):
        net = fake(450)
        self.assertIsNone(search.between(net, "#x", net.stamp(0), net.stamp(449), most=200))
        keep, search.REACH = search.REACH, 200
        try:
            search.around(net, "#x", net.stamp(5), net.stamp(449))
        finally:
            search.REACH = keep
        event, kw = net.told[-1]
        self.assertEqual(("around", []), (event, kw["lines"]))
        self.assertTrue(kw["error"])


@unittest.skipUnless(not WHY, WHY)
class SearchTest(Base):
    def test_an_old_line_found_and_reached(self):
        chan = "#" + rnd("search")      # made up, on the test network only
        d = Chatd(self.net, self.home, self.networks)
        try:
            d.expect(lambda e: e["event"] == "hello", what="hello")
            d.cmd(cmd="start", nick=self.nick, picks=[{"network": "testa", "name": chan}])
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == chan, 30, "joined")
            d.expect(lambda e: e["event"] == "history" and e["target"] == chan, what="first history")
            bob = rnd("bob")
            s = self.other(bob, f"JOIN {chan}")
            said = {}
            for i in range(1, LINES + 1):
                text = f"line {i:03d}" + (f" a {WORD} here" if i in (OLD, LINES - 20, LINES - 2) else "")
                say(s, f"PRIVMSG {chan} :{text}")
                said[i] = text
                time.sleep(0.004)
            times = {}
            for i in range(1, LINES + 1):
                times[i] = d.expect(lambda e, i=i: e["event"] == "msg" and e["text"] == said[i], 30, f"line {i}")["time"]
            d.cmd(cmd="seen", network="testa", target=chan, time=times[LINES])
            d.expect(lambda e: e["event"] == "marker" and e["target"] == chan, what="read marker")
        finally:
            d.stop()

        # Opened again, read to the end: the window has the latest page only, not the old line
        d = Chatd(self.net, self.home, self.networks)
        try:
            h = d.expect(lambda e: e["event"] == "history" and e["target"] == chan, 30, "history again")
            self.assertNotIn(said[OLD], [ln["text"] for ln in h["lines"]])
            self.assertTrue(h["more"])

            d.cmd(cmd="search", network="testa", target=chan, text=WORD)
            f = d.expect(lambda e: e["event"] == "found" and e["target"] == chan, 15, "found")
            self.assertNotIn("error", f)
            self.assertEqual([said[LINES - 2], said[LINES - 20], said[OLD]], [ln["text"] for ln in f["lines"]])
            self.assertEqual((bob, times[OLD], chan), (f["lines"][-1]["from"], f["lines"][-1]["time"], f["lines"][-1]["target"]))

            d.cmd(cmd="search", network="testa", target=chan, text="nothingsuch")
            self.assertEqual([], d.expect(lambda e: e["event"] == "found" and e["text"] == "nothingsuch", 15)["lines"])

            # Reached: the hit and every line from it to the window's oldest, put before them as IrcChat.around does
            hit = f["lines"][-1]
            d.cmd(cmd="around", network="testa", target=chan, time=hit["time"], until=h["edge"])
            a = d.expect(lambda e: e["event"] == "around" and e["target"] == chan, 15, "around")
            self.assertNotIn("error", a)
            have = {ln["id"] for ln in h["lines"]}
            lines = [ln for ln in a["lines"] if ln["id"] not in have] + h["lines"]
            texts = [ln["text"] for ln in lines if ln["text"].startswith("line ")]
            self.assertIn(hit["id"], [ln["id"] for ln in lines])
            first = int(texts[0][5:8])
            self.assertLess(first, OLD)         # the page before it too
            self.assertEqual([said[i] for i in range(first, LINES + 1)], texts)       # no hole, nothing twice
            self.assertEqual(a["more"], first > 1)
        finally:
            d.stop()

        # From a terminal, --json
        env = {**os.environ, "CHAT_ADDR": self.net.addr, "CHAT_USER": self.net.user, "CHAT_PASSWORD": self.net.password}
        out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "search.py"), "--json", "--network", "TestA",
                              chan, WORD], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(0, out.returncode, out.stderr)
        got = json.loads(out.stdout)
        self.assertEqual([said[LINES - 2], said[LINES - 20], said[OLD]], [h["text"] for h in got])
        self.assertEqual(bob, got[0]["from"])
        out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "search.py"), chan, WORD], env=env,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(0, out.returncode, out.stderr)
        self.assertIn(f"{bob}: {said[OLD]}", out.stdout)


if __name__ == "__main__":
    unittest.main()
