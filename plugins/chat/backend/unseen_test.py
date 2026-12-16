"""The bar's unseen rule (#5280, unseen.py): a mention or a private line puts the dot, an ordinary channel line only
counts as unread, and seen anywhere (soju's read marker moved by any device, or one's own reply) clears it."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from unseen import Conversation, order, row, total  # noqa: E402

ME = ("aurora", "aurora_")      # Chat's nick, and the one a network gave (a name taken there)


def t(n):
    return f"2026-12-16T12:00:{n:02d}.000Z"


class RuleTest(unittest.TestCase):
    def test_a_mention_is_unseen_an_ordinary_line_only_unread(self):
        c = Conversation("#lobby", True)
        c.add(t(1), "otso", "hello all", ME, "a")
        c.add(t(2), "otso", "aurora: are you there?", ME, "b")
        c.add(t(3), "otso", "aurora_ too", ME, "c")             # the network's name for one counts as well
        self.assertEqual((c.unseen(), c.unread()), (2, 3))

    def test_a_private_line_is_unseen(self):
        c = Conversation("otso", False)
        c.add(t(1), "otso", "hi", ME, "a")
        self.assertEqual((c.unseen(), c.unread()), (1, 1))

    def test_seen_on_another_device_clears_it(self):
        c = Conversation("otso", False)
        c.add(t(1), "otso", "hi", ME, "a")
        c.add(t(3), "otso", "still there?", ME, "b")
        c.mark(t(1))                    # the phone read the first one
        self.assertEqual(c.unseen(), 1)
        c.mark(t(3))
        self.assertEqual((c.unseen(), c.unread()), (0, 0))
        c.mark(t(2))                    # a marker never goes back
        self.assertEqual(c.marker, t(3))

    def test_lines_at_or_before_the_marker_were_seen(self):
        c = Conversation("#lobby", True)
        c.mark(t(5))
        c.add(t(4), "otso", "aurora: old", ME)
        c.add(t(5), "otso", "aurora: same moment", ME)
        c.add(t(6), "otso", "aurora: new", ME)
        self.assertEqual(c.unseen(), 1)

    def test_ones_own_reply_sees_what_came_before(self):
        c = Conversation("#lobby", True)
        c.add(t(1), "otso", "aurora: ping", ME)
        c.add(t(2), "Aurora", "pong", ME)           # from another client: the marker didn't move
        c.add(t(3), "otso", "aurora: thanks", ME)
        self.assertEqual((c.unseen(), c.unread()), (1, 1))
        self.assertTrue(c.asked)

    def test_not_counted(self):
        c = Conversation("aurora", False)
        c.add(t(1), "NickServ", "You are now identified", ME)
        c.add(t(2), "irc.test.net", "server notice", ME)
        c.add(t(3), "otso", "   ", ME)
        self.assertEqual(c.unread(), 0)

    def test_a_line_from_history_and_live_counts_once(self):
        c = Conversation("otso", False)
        c.add(t(1), "otso", "hi", ME, "m1")
        c.add(t(1), "otso", "hi", ME, "m1")
        self.assertEqual(c.unseen(), 1)

    def test_a_muted_conversation_puts_no_dot(self):
        c = Conversation("#lobby", True)
        c.add(t(1), "otso", "aurora: hi", ME)
        r = row("testa", "TestA", c, {"testa/#lobby"})
        self.assertEqual((r["unseen"], r["unread"], r["muted"]), (0, 1, True))
        self.assertEqual(total([r]), 0)

    def test_restored_from_the_file_until_seen(self):
        """After a restart with soju stopped (watch.py's seed): the counts stay, and any marker or own line clears them."""
        c = Conversation.restored({"target": "#lobby", "private": False, "unseen": 2, "unread": 5, "latest": t(9)})
        self.assertEqual((c.unseen(), c.unread(), c.channel), (2, 5, True))
        c.mark(t(1))
        self.assertEqual(c.unread(), 0)

    def test_order_and_total(self):
        def conv(target, channel, *lines):
            c = Conversation(target, channel)
            for i, (who, text) in enumerate(lines):
                c.add(t(10 + i if channel else 20 + len(target)), who, text, ME)
            return row("testa", "TestA", c, set())
        rows = [conv("#zeta", True, ("otso", "aurora: hey")), conv("#alpha", True), conv("#beta", True, ("otso", "hi")),
                conv("pia", False), conv("otso", False, ("otso", "hi")), conv("kai", False)]
        self.assertEqual([r["target"] for r in order(rows)], ["#zeta", "#beta", "#alpha", "otso", "pia", "kai"])
        self.assertEqual(total(rows), 2)


if __name__ == "__main__":
    unittest.main()
