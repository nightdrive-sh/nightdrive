#!/usr/bin/env python3
"""One's short description and others' (#5220, realname.py): what is hidden as saying nothing, one's own sent to soju
as the realname (a new network's, a change with SETNAME, one made on another computer at the next connect), and
others' from extended-join, WHO and SETNAME. The second half against testnet.py's soju and Ergo; it skips itself
where they aren't built (CI).

    .github/ci/check.py --test plugins/chat/backend/realname_test.py
"""

import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hubconf  # noqa: E402
import ircclient  # noqa: E402
import network  # noqa: E402
import realname  # noqa: E402
import testnet  # noqa: E402
from chatd_test import WHY, Base, Chatd, read_until, rnd, say  # noqa: E402


class Shown(unittest.TestCase):
    def test_a_realname_that_says_something(self):
        self.assertEqual("Otso, builds keyboards", realname.shown("otso", "~otso", "Otso, builds keyboards"))
        self.assertEqual("Valtteri K.", realname.shown("vallu", "vallu", "  Valtteri   K. "))

    def test_hidden_when_it_is_the_name(self):
        for real in ("otso", "Otso", "otso_", "~otso", "", "   ", "realname", "Unknown", "*", "...", "\x02otso\x02"):
            self.assertEqual("", realname.shown("otso", "~o", real), real)
        self.assertEqual("", realname.shown("aurora", "~sojuuser", "sojuuser"), "the ident")

    def test_formatting_goes(self):
        self.assertEqual("bold and red", realname.shown("x", "x", "\x02bold\x02 and \x0304red"))

    def test_own_cleaned(self):
        self.assertEqual("Builds keyboards", realname.clean("  Builds\n  keyboards \x02"))
        self.assertEqual(realname.MAX, len(realname.clean("x" * 80)))
        self.assertEqual("", realname.clean(None))

    def test_who_reply(self):
        m = ircclient.parse(":irc.test 352 me #x ~otso host irc.test otso H@ :0 Otso, builds keyboards")
        self.assertEqual(("otso", "~otso", "Otso, builds keyboards"), realname.who_reply(m.params))
        m = ircclient.parse(":irc.test 352 me #x ~q host irc.test quill H :0")
        self.assertEqual(("quill", "~q", ""), realname.who_reply(m.params))


class Chosen(unittest.TestCase):
    """Cleared is kept apart from never chosen: a clear reaches every network, a new computer changes none."""

    def test_cleared_and_never(self):
        import tempfile
        with tempfile.TemporaryDirectory() as base:
            self.assertIsNone(hubconf.about(base))
            hubconf.set_about("Builds keyboards", base)
            self.assertEqual("Builds keyboards", hubconf.about(base))
            hubconf.set_about("", base)
            self.assertEqual("", hubconf.about(base))

    def test_apart_from_mutes(self):
        """A mute and a description are files of their own (#5222): the Hub keeps one whole file of two changed at
        once, so one computer's mute and another's description both stay. One from before is still read."""
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as base:
            hubconf.write("settings.json", {"about": "Old words", "muted": []}, base)
            self.assertEqual("Old words", hubconf.about(base))
            hubconf.set_about("New words", base)
            hubconf.set_muted("libera/#noisy", True, base)
            self.assertEqual("New words", hubconf.about(base))
            with open(os.path.join(base, "settings.json")) as f:
                self.assertNotIn("New words", f.read())
            with open(os.path.join(base, "about.json")) as f:
                self.assertNotIn("muted", json.load(f))

    def test_given_again_once_when_soju_tells_another(self):
        sent = []
        net = network.Network.__new__(network.Network)
        net.d = type("D", (), {"nick": "me"})()
        net.sess = type("S", (), {"send": lambda _, line: sent.append(line)})()
        net.realname, net.resent = "Old words", ""
        orig = hubconf.about
        hubconf.about = lambda base=None: "New words"
        try:
            net.describe(again=True)            # soju reconnected with the old one
            self.assertEqual(["SETNAME :New words"], sent)
            net.realname = "New wor"            # a network that cuts it: answered cut, not sent again
            net.describe(again=True)
            self.assertEqual(1, len(sent))
            hubconf.about = lambda base=None: None      # never chosen here: soju's left alone
            net.resent, net.realname = "", "Old words"
            net.describe(again=True)
            net.describe()
            self.assertEqual(1, len(sent))
        finally:
            hubconf.about = orig


class Tracked(unittest.TestCase):
    """Others' realnames as lines bring them, told to the window only when they change what it has."""

    def setUp(self):
        self.told = []
        self.net = type("N", (), {"me": "me", "info": {}, "key": "x", "realname": "", "recheck": False,
                                  "emit": lambda _, ev, **kw: self.told.append((ev, kw))})()
        t = self.t = network.Tracked.__new__(network.Tracked)
        t.net, t.nick, t.isupport, t.joined = self.net, "me", {}, {}
        t.topics, t.names, t.away, t._names_in, t.asked_join, t.opped = {}, {}, set(), {}, set(), set()
        t.ops, t._ops_in, t.voices, t._voices_in, t.modes = {}, {}, {}, {}, {}
        t.realnames, t.who_asked, t._who_in = {}, set(), {}

    def realnames(self):
        return [kw["names"] for ev, kw in self.told if ev == "realnames"]

    def test_who_then_join_setname_and_nick(self):
        t = self.t
        t._track(ircclient.parse(":irc.test 352 me #x ~otso h irc.test otso H :0 Otso, builds keyboards"))
        t._track(ircclient.parse(":irc.test 352 me #x ~quill h irc.test quill H :0 quill"))
        self.assertEqual([], self.realnames(), "told once the reply ends")
        t._track(ircclient.parse(":irc.test 315 me #x :End of /WHO list."))
        self.assertEqual([{"otso": "Otso, builds keyboards", "quill": ""}], self.realnames())

        t._track(ircclient.parse(":hazel!~hz@h JOIN #x hazel :Hazel, photos"))      # extended-join
        t._track(ircclient.parse(":otso!~otso@h SETNAME :Otso in Tampere"))
        t._track(ircclient.parse(":otso!~otso@h SETNAME :Otso in Tampere"))           # the same: nothing new
        self.assertEqual([{"hazel": "Hazel, photos"}, {"otso": "Otso in Tampere"}], self.realnames()[1:])
        t._track(ircclient.parse(":otso!~otso@h NICK otso_afk"))
        self.assertEqual("Otso in Tampere", t.realnames["otso_afk"])

    def test_a_rename_carries_it_and_a_quit_forgets_it(self):
        t = self.t
        t._track(ircclient.parse(":otso!~o@h JOIN #x otso :builds keyboards"))
        t._track(ircclient.parse(":alice!~a@h JOIN #x alice :Alice from Oulu"))
        t._track(ircclient.parse(":otso!~o@h NICK otso_afk"))
        self.assertEqual({"otso_afk": "builds keyboards"}, self.realnames()[-1], "told under the new name")
        t._track(ircclient.parse(":alice!~a@h QUIT :bye"))
        self.assertEqual({"alice": None}, self.realnames()[-1])
        self.assertNotIn("alice", t.realnames)
        t._track(ircclient.parse(":carol!~c@h JOIN #x carol :Carol from Turku"))
        t._track(ircclient.parse(":carol!~c@h NICK otso_afk"))
        self.assertEqual({"otso_afk": "Carol from Turku"}, self.realnames()[-1], "not the previous holder's")
        t._track(ircclient.parse(":bob!~b@h NICK otso_afk"))       # bob's never known: otso_afk's is forgotten
        self.assertEqual({"otso_afk": None}, self.realnames()[-1])

    def test_own_setname_is_kept(self):
        self.t._track(ircclient.parse(":me!~me@h SETNAME :Builds keyboards"))
        self.assertEqual("Builds keyboards", self.net.realname)
        self.assertEqual([{"me": "Builds keyboards"}], self.realnames(), "one's own row in Users")

    def test_a_refusal_is_said(self):
        self.t._track(ircclient.parse("FAIL SETNAME INVALID_REALNAME :Realname is too long"))
        self.assertEqual("failed", self.told[-1][0])
        self.assertIn("Realname is too long", self.told[-1][1]["why"])


def whois(sock, nick):
    """The realname another client's /whois shows (311's last parameter)."""
    say(sock, f"WHOIS {nick}")
    got = read_until(sock, " 318 ")
    line = next(ln for ln in got.splitlines() if " 311 " in ln and f" {nick} " in ln)
    return ircclient.parse(line.strip()).params[-1]


@unittest.skipUnless(not WHY, WHY)
class OnTheNetworks(Base):
    def wait_whois(self, sock, nick, want, timeout=10):
        end = time.monotonic() + timeout
        got = ""
        while time.monotonic() < end:
            got = whois(sock, nick)
            if got == want:
                return
            time.sleep(0.3)
        self.assertEqual(want, got)

    def test_own_description_reaches_whois(self):
        home, env = self.fresh("desc")
        nick, chan = rnd("me"), "#" + rnd("rn")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello", what="hello")
            d.cmd(cmd="about", value="  Builds   keyboards\x02 in Tampere ")
            d.expect(lambda e: e["event"] == "about" and e["text"] == "Builds keyboards in Tampere", what="cleaned")
            self.assertEqual("Builds keyboards in Tampere", hubconf.about(env["CHAT_HUB_DIR"]))

            # A new network: soju gets the description as its realname
            d.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": chan}])
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == chan, 30, "joined")
            bob = self.other(rnd("bob"))
            self.wait_whois(bob, nick, "Builds keyboards in Tampere")

            # Changed: SETNAME on the network at once (Ergo has it). soju stores it, though its LISTNETWORKS says the old
            # one until it restarts (backend README): the next connection's SETNAME from soju tells the right one
            d.cmd(cmd="about", value="Second words")
            self.wait_whois(bob, nick, "Second words")

            # Emptied: just the name, as before
            d.cmd(cmd="about", value="")
            self.wait_whois(bob, nick, nick)
        finally:
            d.stop()

        # Changed on another computer (the shared folder): given to the network at the next connect
        hubconf.set_about("From the other computer", env["CHAT_HUB_DIR"])
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "about" and e["text"] == "From the other computer", what="shared")
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == chan, 30, "joined again")
            self.wait_whois(bob, nick, "From the other computer")
        finally:
            d.stop()

        # A computer with none chosen yet (new, its shared folder empty) leaves soju's as it is, not the nick
        other = {**env, "CHAT_HUB_DIR": home + "-new-hub"}
        d = Chatd(self.net, home + "-new", self.networks, other)
        try:
            d.expect(lambda e: e["event"] == "hello", what="hello")
            d.cmd(cmd="start", nick=nick, picks=[])
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == chan, 30, "joined on the new one")
            time.sleep(1)
            self.assertEqual("From the other computer", whois(bob, nick))
        finally:
            d.stop()

    def test_others_descriptions(self):
        home, env = self.fresh("others")
        nick, chan = rnd("me"), "#" + rnd("rw")
        dave = rnd("dave")
        dave_s = testnet.direct(self.net.ports["TestA"], dave, "Dave, fixes old radios")
        self.others.append(dave_s)
        say(dave_s, f"JOIN {chan}")
        read_until(dave_s, " 366 ")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello", what="hello")
            d.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": chan}])
            d.expect(lambda e: e["event"] == "names" and e["channel"] == chan, 30, "names")
            # Asked when the window shows them: the people already there, with WHO
            d.cmd(cmd="who", network="testa", target=chan)
            got = d.expect(lambda e: e["event"] == "realnames" and dave in e["names"], what="dave's realname")
            self.assertEqual("Dave, fixes old radios", got["names"][dave])
            self.assertEqual("", got["names"].get(nick, ""), "one's own is the nick: hidden")
            # Someone joining: extended-join brings theirs, hidden when it is just their name (testnet's clients')
            carol = rnd("carol")
            self.other(carol, f"JOIN {chan}")
            got = d.expect(lambda e: e["event"] == "realnames" and carol in e["names"], what="carol's realname")
            self.assertEqual("", got["names"][carol])
        finally:
            d.stop()


if __name__ == "__main__":
    unittest.main()
