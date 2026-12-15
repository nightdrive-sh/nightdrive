#!/usr/bin/env python3
"""A private conversation's name as the person writes it (#5199): after a restart soju's TARGETS gives it casefolded
("chanserv", "otso"), and the sidebar showed it so. Against testnet.py's soju and Ergo, as chatd_test.py runs it
(skipped where they aren't built).

    .github/ci/check.py --test plugins/chat/backend/names_case_test.py
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chatd_test import WHY, Base, Chatd, rnd  # noqa: E402


@unittest.skipUnless(not WHY, WHY)
class NamesCase(Base):
    def test_names_keep_their_case_after_a_restart(self):
        home, env = self.fresh("case")
        me = rnd("me")
        otso, pekka = rnd("Otso"), rnd("Pekka")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello", what="hello")
            d.cmd(cmd="start", nick=me, picks=[{"network": "testa", "name": "#lobby"}])
            d.expect(lambda e: e["event"] == "joined", 30, "joined")
            # Otso writes first; Pekka never answers, so the name is as one typed it
            self.other(otso, f"PRIVMSG {me} :hei vaan")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == "hei vaan", what="Otso's line")
            self.other(pekka)
            d.cmd(cmd="send", network="testa", target="#lobby", text=f"/msg {pekka} moi")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == "moi", what="own line's echo")
            time.sleep(0.3)
        finally:
            d.stop()

        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello", what="hello again")
            got = set()
            for _ in range(2):
                e = d.expect(lambda e: e["event"] == "conversation", 30, "a conversation")
                got.add(e["nick"])
            self.assertEqual({otso, pekka}, got)
            h = d.expect(lambda e: e["event"] == "history" and e["target"] == otso, what="Otso's history")
            self.assertEqual("hei vaan", h["lines"][-1]["text"])
        finally:
            d.stop()


if __name__ == "__main__":
    unittest.main()
