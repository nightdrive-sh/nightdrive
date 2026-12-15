#!/usr/bin/env python3
"""reserve.py against NickServ's recorded words, without a network (#5210): OFTC's success was read as a refusal, its
password thrown away, and the card offered the reservation again. OFTC's lines are oftc-ircservices' (languages/
nickserv.en.lang: NS_REG_COMPLETE, NS_REG_VERIFY_LINK, NS_ALREADY_REG, NS_INVALID_EMAIL, NS_REVERIFY_ALREADY), the first
as it reached Jari on 15.12.2026."""

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["CHAT_NO_KEYRING"] = "1"     # the user's keyring is never reached (#4751)

import reserve  # noqa: E402

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "networks.json")) as f:
    OFTC = json.load(f)["networks"]["oftc"]

OFTC_REGISTERED = [
    "Nickname aurora has been registered successfully and is now yours to use. See HELP SET for information on "
    "settings that you can set on your new nickname. If you change nickname or reconnect to the IRC network you will "
    "be required to identify using the password you chose when you registered. See HELP IDENTIFY for more "
    "information on identifying your nickname. To complete the registration, the nickname must be VERIFIED. Note "
    "that we do not validate the e-mail address.",
    "To verify your nick, please visit the following link in your browser: "
    "https://services.oftc.net/verify/aurora:1797332409:madeup1 This link expires in 1 hour. If the link expires, "
    "see REVERIFY.",
]
OFTC_NEW_LINK = ["To verify your nick, please visit the following link in your browser: "
                 "https://services.oftc.net/verify/aurora:1797336000:madeup2 This link expires in 1 hour. If the link "
                 "expires, see REVERIFY."]
OFTC_VERIFIED = ["You're already verified."]
OFTC_TAKEN = ["Nickname aurora is already registered. If this is your nickname you may try IDENTIFY instead. If this "
              "is not your nickname then it may have been registered by someone else first. Please choose another "
              "nickname and try again."]
OFTC_BAD_EMAIL = ["nope is not a valid e-mail address. Please use a valid e-mail address so that you may recover "
                  "your password should you forget it."]
# Atheme's (Libera's) success, which must still be one
LIBERA_REGISTERED = ["aurora is now registered to a@example.test, with the password made-up.",
                     "An email containing nickname activation instructions has been sent to a@example.test.",
                     "If you do not complete registration within one day, your nickname will expire."]


class Fake:
    def __init__(self, home, key, info):
        self.sent, self.told = [], []
        d = type("D", (), {})()
        d.home, d.state, d.lock, d.nick = home, {}, threading.RLock(), "aurora"
        d._save = lambda: None
        sess = type("S", (), {"nick": "aurora", "send": lambda _, line: self.sent.append(line)})()
        net = type("N", (), {"key": key, "d": d, "sess": sess, "info": info,
                             "emit": lambda _, ev, **kw: self.told.append((ev, kw))})()
        self.names = reserve.Names(net)
        self.home, self.key = home, key

    def answer(self, lines):
        for ln in lines:
            self.names.heard(ln)
        self.names.pending["last"] -= 10
        self.names.tick()

    def last(self):
        return [kw for ev, kw in self.told if ev == "reserve"][-1]

    def kept(self):
        try:
            with open(os.path.join(self.home, "names.json")) as f:
                return json.load(f).get(self.key)
        except OSError:
            return None


class ReserveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def net(self, key="oftc", info=None):
        home = os.path.join(self.tmp, key)
        os.makedirs(home)
        return Fake(home, key, info or OFTC)

    def test_oftc_success_is_a_success(self):
        f = self.net()
        f.names.first()
        f.names.reserve("a@example.test")
        pw = f.kept()["password"]
        f.answer(OFTC_REGISTERED)
        got = f.last()
        self.assertEqual(("browser", "", ""), (got["state"], got["error"], got["note"]))
        self.assertEqual("https://services.oftc.net/verify/aurora:1797332409:madeup1", got["url"])
        self.assertEqual({"account": "aurora", "password": pw}, f.kept())     # kept, not thrown away
        self.assertNotIn("PRIVMSG BouncerServ :sasl reset", f.sent)
        # No SASL on OFTC: soju sends IDENTIFY itself on each connection
        self.assertIn(f'PRIVMSG BouncerServ :network update oftc -connect-command "PRIVMSG NickServ :IDENTIFY {pw} aurora"',
                      f.sent)

    def test_oftc_page_done_leads_to_the_done_card(self):
        f = self.net()
        f.names.first()
        f.names.reserve("a@example.test")
        f.answer(OFTC_REGISTERED)
        f.names.dismiss()                                   # Done, before the page was done
        self.assertEqual("PRIVMSG NickServ :REVERIFY", f.sent[-1])
        self.assertEqual("asking", f.last()["state"])
        f.answer(OFTC_NEW_LINK)
        got = f.last()
        self.assertEqual("browser", got["state"])
        self.assertIn("doesn't see it done", got["note"])
        self.assertEqual("", got["error"])
        self.assertTrue(got["url"].endswith("madeup2"))
        f.names.dismiss()                                   # Done again, now that it is
        f.answer(OFTC_VERIFIED)
        got = f.last()
        self.assertEqual(("done", "", ""), (got["state"], got["error"], got["note"]))
        self.assertTrue(got["reserved"])
        f.names.show_password("card")
        self.assertEqual(f.kept()["password"], f.told[-1][1]["password"])

    def test_oftc_page_can_be_left_and_done_is_never_silent(self):
        f = self.net()
        f.names.first()
        f.names.reserve("a@example.test")
        f.answer(OFTC_REGISTERED)
        f.names.burst()                                     # Chat asks itself …
        f.names.dismiss()                                   # … and Done meanwhile: Asking shown, one REVERIFY
        self.assertEqual("asking", f.last()["state"])
        self.assertEqual(1, f.sent.count("PRIVMSG NickServ :REVERIFY"))
        f.names.pending["until"] = 0                        # no answer
        f.names.tick()
        self.assertIn("didn't answer", f.last()["error"])
        f.names.dismiss()
        f.answer(OFTC_NEW_LINK)
        self.assertIn("doesn't see it done", f.last()["note"])
        f.names.dismiss()                                   # Done again, still not done: left, no more asking
        f.answer(OFTC_NEW_LINK)
        self.assertEqual("done", f.last()["state"])
        f.names._set(**{**f.names.state, "linked": 0})
        n = len(f.sent)
        f.names.tick()
        self.assertEqual(n, len(f.sent))

    def test_identify_is_escaped_for_soju(self):
        f = self.net()
        f.names.net.sess.nick = 'a\\b"'
        f.names.first()
        f.names.reserve("a@example.test")
        pw = f.kept()["password"]
        f.answer(OFTC_REGISTERED)
        self.assertIn(f'-connect-command "PRIVMSG NickServ :IDENTIFY {pw} a\\\\b\\""', f.sent[-1 if "network" in f.sent[-1] else -2])

    def test_oftc_page_checked_by_chat_itself(self):
        """Chat opening, or the link getting old: REVERIFY asked without the card saying Asking."""
        f = self.net()
        f.names.first()
        f.names.reserve("a@example.test")
        f.answer(OFTC_REGISTERED)
        f.names.burst()
        self.assertEqual("PRIVMSG NickServ :REVERIFY", f.sent[-1])
        self.assertEqual("browser", f.last()["state"])
        f.answer(OFTC_NEW_LINK)
        self.assertEqual(("browser", ""), (f.last()["state"], f.last()["note"]))
        n = len(f.sent)
        f.names.tick()                                      # a fresh link: nothing asked
        self.assertEqual(n, len(f.sent))
        f.names._set(**{**f.names.state, "linked": time.time() - reserve.LINK_LIFE - 1})
        f.names.tick()
        self.assertEqual("PRIVMSG NickServ :REVERIFY", f.sent[-1])
        f.answer(OFTC_VERIFIED)
        self.assertEqual("done", f.last()["state"])

    def test_logged_in_on_the_page_step_still_asks_for_the_page(self):
        f = self.net()
        f.names.first()
        f.names.reserve("a@example.test")
        f.answer(OFTC_REGISTERED)
        f.names.account("aurora")                           # WHOIS: identified, not yet verified
        self.assertEqual("browser", f.names.state["state"])

    def test_oftc_refusals_are_errors(self):
        f = self.net()
        f.names.first()
        f.names.reserve("a@example.test")
        f.answer(OFTC_TAKEN)
        got = f.last()
        self.assertEqual("offer", got["state"])
        self.assertTrue(got["error"].startswith("Nickname aurora is already registered."))
        self.assertTrue(got["error"].endswith("Please choose another nickname and try again."))   # whole, no cut
        self.assertIsNone(f.kept())
        self.assertIn("PRIVMSG BouncerServ :sasl reset", f.sent)
        f.names.reserve("nope@example.invalid")
        f.answer(OFTC_BAD_EMAIL)
        self.assertIn("not a valid e-mail address", f.last()["error"])

    def test_unknown_words_are_a_note_and_keep_the_password(self):
        f = self.net()
        f.names.first()
        f.names.reserve("a@example.test")
        pw = f.kept()["password"]
        f.answer(["Your request has been queued by the services robot."])
        got = f.last()
        self.assertEqual(("offer", ""), (got["state"], got["error"]))
        self.assertEqual("Your request has been queued by the services robot.", got["note"])
        self.assertEqual(pw, f.kept()["password"])
        self.assertNotIn("PRIVMSG BouncerServ :sasl reset", f.sent)
        f.names.reserve("a@example.test")                   # again: the same password
        self.assertIn(f"PRIVMSG NickServ :REGISTER {pw} a@example.test", f.sent)
        # "already registered" after such words may be the first try's success: its password tells (review)
        f.answer(OFTC_TAKEN)
        self.assertEqual(f"PRIVMSG NickServ :IDENTIFY {pw} aurora", f.sent[-1])
        self.assertEqual("asking", f.last()["state"])
        f.answer(["You are successfully identified as aurora."])
        self.assertEqual("browser", f.last()["state"])
        self.assertEqual(pw, f.kept()["password"])
        self.assertTrue([x for x in f.sent if "-connect-command" in x])

    def test_unanswered_register_then_taken_is_checked(self):
        """Review of #5210: a REGISTER whose answer never came may have registered; the next try's "already
        registered" asks with IDENTIFY, and a failed one is someone else's."""
        f = self.net()
        f.names.first()
        f.names.reserve("a@example.test")
        f.names.pending["until"] = 0                        # no answer in time
        f.names.tick()
        self.assertTrue(f.names.state["unclear"])
        f.names.reserve("a@example.test")
        f.answer(OFTC_TAKEN)
        self.assertIn("IDENTIFY", f.sent[-1])
        f.answer(["Identify failed as aurora. You may have entered an incorrect password."])
        self.assertEqual("offer", f.last()["state"])
        self.assertIn("someone else's", f.last()["error"])
        self.assertIsNone(f.kept())
        # Chat closed while REGISTER was asked: unclear too
        f.names.reserve("a@example.test")
        f.names.pending = None
        f.names.burst()
        self.assertTrue(f.names.state["unclear"])

    def test_libera_success_still_asks_for_the_code(self):
        f = self.net("libera", {"name": "Libera", "reserve": {"how": "code"}})
        f.names.first()
        f.names.reserve("a@example.test")
        f.answer(LIBERA_REGISTERED)
        self.assertEqual(("code", ""), (f.last()["state"], f.last()["error"]))
        self.assertFalse([s for s in f.sent if "connect-command" in s])     # SASL there: no IDENTIFY

    def test_a_success_misread_before_is_taken_up(self):
        """Jari's OFTC name (15.12.2026): the success kept as an error, its password set anew and put back."""
        f = self.net()
        misread = reserve.said(OFTC_REGISTERED[:1])[:200]
        f.names._set(state="offer", stage="register", account="aurora", email="a@example.test", error=misread)
        f.names.burst()                                     # no password: still the offer
        self.assertEqual("offer", f.last()["state"])
        f.names._keep("aurora", "made-up-pw")
        f.names.burst()
        self.assertIn('PRIVMSG BouncerServ :network update oftc -connect-command "PRIVMSG NickServ :IDENTIFY '
                      'made-up-pw aurora"', f.sent)
        self.assertEqual("PRIVMSG NickServ :REVERIFY", f.sent[-1])
        self.assertEqual(("browser", ""), (f.last()["state"], f.last()["error"]))
        f.answer(OFTC_NEW_LINK)
        self.assertTrue(f.last()["url"].endswith("madeup2"))

    def test_said_is_whole(self):
        self.assertEqual(OFTC_TAKEN[0], reserve.said(OFTC_TAKEN))


import testnet  # noqa: E402


@unittest.skipUnless(not testnet.available(), testnet.available())
class IdentifyThroughSojuTest(unittest.TestCase):
    """A network without SASL (OFTC): soju takes the connect-command as Chat words it, and logs in with it on its own.
    On TestB (Ergo, no mail), whose SASL soju's copy is taken away to stand for OFTC's missing one."""

    def test_soju_identifies_by_itself(self):
        import ircclient
        net = testnet.TestNet().start()
        self.addCleanup(net.stop)
        b = ircclient.Bouncer(net.addr, net.user, net.password)
        self.addCleanup(b.close)
        netid = b.add_network(**{**net.network("TestB"), "name": "testb", "nickname": "aurora"})
        s = ircclient.Session(net.addr, net.user, net.password, netid, nick="aurora")
        self.addCleanup(s.close)
        home = os.path.join(tempfile.mkdtemp(), "h")
        self.addCleanup(shutil.rmtree, os.path.dirname(home))
        os.makedirs(home)
        f = Fake(home, "testb", {"name": "TestB", "reserve": {"how": "browser", "identify": "IDENTIFY {account} {password}"}})
        f.names.net.sess = s
        self._wait_connected(b, netid)
        f.names.first()
        f.names.reserve("a@example.test")
        end = time.monotonic() + 15
        while f.names.pending and time.monotonic() < end:
            for m in s.messages(0.3):
                if m["from"].lower() == "nickserv":
                    f.names.heard(m["text"])
            f.names.tick()
            if f.names.pending and f.names.pending["lines"]:
                f.names.pending["last"] -= 10
        self.assertEqual("browser", f.names.state["state"], f.told)
        s.send("PRIVMSG BouncerServ :sasl reset")       # OFTC has no SASL: only the connect-command can log in
        s.sync()
        for state in ("false", "true"):
            s.send(f"PRIVMSG BouncerServ :network update -enabled={state}")
            self._wait_connected(b, netid, "connected" if state == "true" else "disconnected")
        time.sleep(1)       # the connect-command, sent once connected
        s.send("WHOIS aurora")
        got = s.until(lambda m: m.command == "318", fail=("401",))
        self.assertIn("330", [m.command for m in got], "not logged in after reconnecting")

    def _wait_connected(self, b, netid, want="connected"):
        end = time.monotonic() + 15
        while next(n.get("state") for n in b.networks() if n["id"] == netid) != want:
            self.assertLess(time.monotonic(), end, f"testb never {want}")
            time.sleep(0.2)


if __name__ == "__main__":
    unittest.main()
