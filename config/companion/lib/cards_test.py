"""The confirmation card on the phone (cards.py, #4398): taken only while you are away and a phone can see it, kept
without its text in the state, answered once, timed out, and its socket with no request that allows. The socket is
tried for real with config/mcp/phone.py, confirm.py's side, in a throwaway runtime folder.

    .github/ci/check.py --test config/companion/lib/cards_test.py
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, "../../mcp"))
import cards  # noqa: E402
import phone  # noqa: E402

CID = "0123456789abcdef"


def card(**more):
    return {"id": CID, "title": "Send an email", "source": "Mail", "tool": "mail_send", "timeout": 300,
            "fields": [{"label": "Body", "text": "Hi Maija, the code is 4711", "long": False}], **more}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    def setUp(self):
        self.away = {"away": True, "why": "idle"}
        self.seen = True
        self.pushed = []
        self.clock = Clock()
        self.cards = cards.Cards(lambda: self.away, lambda: self.seen, notify=self.pushed.append, clock=self.clock)


class Offer(Base):
    def test_at_the_computer_the_screens_alone(self):
        self.away = {"away": False, "why": ""}
        self.assertEqual(self.cards.offer(card()), {"skip": True})
        self.assertEqual(self.cards.state(), [])

    def test_no_phone_to_see_it(self):
        self.seen = False
        self.assertEqual(self.cards.offer(card()), {"skip": True})

    def test_odd_cards(self):
        for odd in (None, "x", card(id="../x"), card(id=CID.upper()), card(id=CID + "\n"),
                    dict(card(), fields="no"), card(fields=[{"text": "x" * (cards.CARD_MAX + 1)}])):
            self.assertEqual(self.cards.offer(odd), {"skip": True})

    def test_taken(self):
        self.assertEqual(self.cards.offer(card()), {"id": CID, "desk": True})
        listed = self.cards.state()
        self.assertEqual([c["id"] for c in listed], [CID])
        self.assertNotIn("4711", str(listed))           # the state has no text; the page asks for the card
        self.assertIn("4711", str(self.cards.get([CID])))
        # the push names the tool, never what it would send
        self.assertEqual(self.pushed[0]["body"], "Send an email: Allow or Deny")
        self.assertNotIn("4711", str(self.pushed))

    def test_locked_not_on_the_screen(self):
        self.away = {"away": True, "why": "locked"}
        self.assertEqual(self.cards.offer(card())["desk"], False)


class Answer(Base):
    def setUp(self):
        super().setUp()
        self.cards.offer(card())

    def test_once(self):
        self.assertEqual(self.cards.answer(CID), "pending")
        self.assertEqual(self.cards.post([CID, "allow"], {}), (200, {"ok": True}))
        self.assertEqual(self.cards.state(), [])
        self.assertEqual(self.cards.post([CID, "deny"], {})[0], 409)     # answered already
        self.assertEqual(self.cards.answer(CID), "allow")
        self.assertEqual(self.cards.answer(CID), "gone")

    def test_rest_only_where_offered(self):
        self.assertEqual(self.cards.post([CID, "rest"], {})[0], 400)
        self.cards.offer(card(id="fedcba9876543210", rest=True))
        self.assertEqual(self.cards.post(["fedcba9876543210", "rest"], {})[0], 200)

    def test_timeout(self):
        self.clock.now += 300 + cards.GRACE + 1
        self.assertEqual(self.cards.state(), [])
        self.assertEqual(self.cards.post([CID, "allow"], {})[0], 409)   # too late: it allows nothing
        self.assertEqual(self.cards.answer(CID), "timeout")

    def test_withdrawn(self):
        self.cards.withdraw(CID)
        self.assertEqual(self.cards.post([CID, "allow"], {})[0], 409)
        self.assertEqual(self.cards.answer(CID), "gone")

    def test_no_such_answer(self):
        self.assertEqual(self.cards.post([CID, "yes"], {})[0], 404)
        self.assertEqual(self.cards.get(["nope"])[0], 404)


class Socket(unittest.TestCase):
    """phone.py against cards.serve: offer, answer, withdraw, and nothing that allows"""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.dir})
        env.start()
        self.addCleanup(env.stop)
        self.cards = cards.Cards(lambda: {"away": True, "why": "set"}, lambda: True)
        self.srv = cards.serve(self.cards, phone.path())
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def test_offer_answer_withdraw(self):
        self.assertEqual(phone.offer(card()), {"id": CID, "desk": True})
        self.assertEqual(phone.answer(CID), "pending")
        self.cards.decide(CID, "deny")
        self.assertEqual(phone.answer(CID), "deny")
        phone.offer(card())
        phone.withdraw(CID)
        self.assertEqual(phone.answer(CID), "gone")

    def test_nothing_allows(self):
        phone.offer(card())
        for op in ("allow", "decide", "rest", "answer_set"):
            self.assertIn("error", phone.call({"op": op, "id": CID, "answer": "allow"}))
        self.assertEqual(phone.answer(CID), "pending")

    def test_another_user_is_refused(self):
        with mock.patch.object(cards.access, "peer_uid", return_value=os.getuid() + 1):
            self.assertIsNone(phone.offer(card()))

    def test_no_companion(self):
        self.srv.shutdown()
        self.srv.server_close()
        os.unlink(phone.path())
        self.assertIsNone(phone.offer(card()))
        self.assertIsNone(phone.answer(CID))
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(phone.path())         # no runtime folder: no fallback to the user's own


if __name__ == "__main__":
    unittest.main()
