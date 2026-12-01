#!/usr/bin/env python3
"""calendar.invitation from Mail's new-mail hook (invitation_signal.py, #3770): python3 invitation_signal_test.py.
notmuch and Calendar are stood in for: which messages have an invitation, and what Calendar reads of each."""

import sys
import unittest
from pathlib import Path
from unittest import mock

# CI runs the tests with python3 -I, which leaves the script's own folder off the path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import invitation_signal  # noqa: E402

INFOS = {
    "a@x": {"method": "REQUEST", "state": "new", "title": "Planning", "start": "2030-01-02T10:00", "uid": "U1",
            "organizer": {"name": "Matti", "address": "matti@example.com"}},
    "b@x": {"method": "REQUEST", "state": "added", "title": "Old news", "uid": "U2"},
    "c@x": {"method": "CANCEL", "state": "cancelled", "title": "Off", "uid": "U3"},
    "d@x": {"method": "PUBLISH", "state": "changed", "title": "Train", "start": "2030-01-03", "uid": "U4",
            "organizer": {"address": "mailto:tickets@example.com"}},
    "e@x": {"error": "Calendar couldn't read it."},
}


class Announce(unittest.TestCase):
    def run_with(self, mids, calendar=True):
        sent = []
        with mock.patch.object(invitation_signal, "with_invitation", side_effect=lambda m: [x for x in m if x in INFOS]), \
                mock.patch.object(invitation_signal.invitation, "part", side_effect=lambda m: m.encode()), \
                mock.patch.object(invitation_signal.invitation, "ask", side_effect=lambda d, a: INFOS[d.decode()]), \
                mock.patch.object(invitation_signal.invitation.CALENDAR.__class__, "exists", return_value=calendar):
            n = invitation_signal.announce(mids, lambda t, d, key=None: sent.append((t, d, key)) or True, str)
        return n, sent

    def test_only_what_asks_something(self):
        n, sent = self.run_with(["a@x", "b@x", "c@x", "d@x", "e@x", "plain@x"])
        self.assertEqual(n, 2)
        self.assertEqual(sent[0], ("calendar.invitation", {"title": "Planning", "from": "matti@example.com",
                                                           "name": "Matti", "start": "2030-01-02T10:00", "state": "new",
                                                           "method": "REQUEST", "uid": "U1", "mail": "a@x"}, "U1"))
        self.assertEqual((sent[1][1]["method"], sent[1][1]["state"], sent[1][1]["from"]),
                         ("PUBLISH", "changed", "tickets@example.com"))

    def test_without_calendar_nothing(self):
        self.assertEqual(self.run_with(["a@x"], calendar=False), (0, []))

    def test_at_most_each_max(self):
        many = [f"m{i}" for i in range(9)]
        for m in many:
            INFOS[m] = dict(INFOS["a@x"], uid=m)
        self.assertEqual(self.run_with(many)[0], invitation_signal.EACH_MAX)


if __name__ == "__main__":
    unittest.main()
