#!/usr/bin/env python3
"""A channel's history a page at a time (#5234), against testnet.py's soju and Ergo: 300 lines in a made-up channel,
read up to the 50th; opened again, the history reaches back to the read marker, and `older` brings the pages before it
until soju has no more, every line once and in order. history.py's own helpers without a network too.

The network part skips itself where soju or Ergo isn't built (CI): plugins/chat/backend/build-poc.sh builds them.
"""

import os
import sys
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import history  # noqa: E402
import testnet  # noqa: E402
from chatd_test import Base, Chatd, rnd, say  # noqa: E402

WHY = testnet.available()
LINES = 300
READ = 50


class HelpersTest(unittest.TestCase):
    def test_a_millisecond_later(self):
        self.assertEqual("2026-12-15T12:00:00.124Z", history.later("2026-12-15T12:00:00.123Z"))
        self.assertEqual("2026-12-16T00:00:00.000Z", history.later("2026-12-15T23:59:59.999Z"))
        self.assertEqual("", history.later("yesterday"))

    def test_page_size_follows_soju(self):
        sess = types.SimpleNamespace(isupport={})
        self.assertEqual(history.PAGE, history.page_size(sess))
        sess.isupport["CHATHISTORY"] = "1000"
        self.assertEqual(history.PAGE, history.page_size(sess))
        sess.isupport["CHATHISTORY"] = "40"
        self.assertEqual(40, history.page_size(sess))

    def test_cap_on_opening(self):
        """A marker older than CAP lines: opening stops at CAP, and the rest comes by scrolling."""
        lines = [{"time": f"2026-12-15T10:00:{i // 1000:02d}.{i % 1000:03d}Z", "id": str(i), "text": str(i)}
                 for i in range(5000)]

        def page(net, target, before=None):
            older = [ln for ln in lines if not before or ln["time"] < history.later(before)]
            return older[-history.PAGE:], len(older) >= history.PAGE

        real, history.page = history.page, page
        try:
            got, more = history.opening(None, "#x", lines[0]["time"])
        finally:
            history.page = real
        self.assertTrue(more)
        self.assertGreaterEqual(len(got), history.CAP)
        self.assertLess(len(got), history.CAP + history.PAGE)
        self.assertEqual(lines[-1], got[-1])
        self.assertEqual(len(got), len({ln["id"] for ln in got}))



@unittest.skipUnless(not WHY, WHY)
class HistoryTest(Base):
    def test_back_to_the_marker_then_page_by_page_to_the_beginning(self):
        chan = "#" + rnd("pages")       # made up, on the test network only
        d = Chatd(self.net, self.home, self.networks)
        try:
            d.expect(lambda e: e["event"] == "hello", what="hello")
            d.cmd(cmd="start", nick=self.nick, picks=[{"network": "testa", "name": chan}])
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == chan, 30, "joined")
            d.expect(lambda e: e["event"] == "history" and e["target"] == chan, what="first history")
            bob = self.other(rnd("bob"), f"JOIN {chan}")
            for i in range(1, LINES + 1):
                say(bob, f"PRIVMSG {chan} :line {i:03d}")
                time.sleep(0.004)       # a millisecond of their own each, as people type (a burst shares one)
            times = {}
            for i in range(1, LINES + 1):
                got = d.expect(lambda e, i=i: e["event"] == "msg" and e["text"] == f"line {i:03d}", 30, f"line {i}")
                times[i] = got["time"]
            d.cmd(cmd="seen", network="testa", target=chan, time=times[READ])
            d.expect(lambda e: e["event"] == "marker" and e["target"] == chan, what="read marker")
        finally:
            d.stop()

        d = Chatd(self.net, self.home, self.networks)
        try:
            h = d.expect(lambda e: e["event"] == "history" and e["target"] == chan, 30, "history again")
            texts = [ln["text"] for ln in h["lines"]]
            self.assertEqual(times[READ], h["marker"])
            # Back to the marker: the line read last and everything since are there, more than one page
            self.assertIn(f"line {READ:03d}", texts, (h["more"], h["marker"], h["lines"][0]["time"]))
            self.assertEqual(f"line {LINES:03d}", texts[-1])
            self.assertGreater(len(texts), history.PAGE)
            self.assertTrue(h["more"])

            # Scrolled to the top: page by page, until soju has no more
            pages = 0
            while h["more"]:
                d.cmd(cmd="older", network="testa", target=chan, before=h["lines"][0]["time"])
                o = d.expect(lambda e: e["event"] == "older" and e["target"] == chan, what="older page")
                self.assertEqual(h["lines"][0]["time"], o["before"])
                have = {ln["id"] for ln in h["lines"]}
                new = [ln for ln in o["lines"] if ln["id"] not in have]     # as IrcChat.older keeps them
                h = {"lines": new + h["lines"], "more": o["more"] and bool(new)}
                pages += 1
                self.assertLess(pages, 10)
            texts = [ln["text"] for ln in h["lines"] if ln["text"].startswith("line ")]
            self.assertEqual([f"line {i:03d}" for i in range(1, LINES + 1)], texts)
        finally:
            d.stop()


if __name__ == "__main__":
    unittest.main()
