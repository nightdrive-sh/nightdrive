#!/usr/bin/env python3
"""What notifies (mention.py, #5164), the same cases as the window's Nick.js names(): a nickname ending in - or
holding [ ], case, a word inside another, one's own lines, the services', a server's; and the hub's files
(hubconf.py): hub.json's address, muted kept per network/target, the push file written only when it changed.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubconf  # noqa: E402
import mention  # noqa: E402


def chan(t):
    return t.startswith("#")


class MentionTest(unittest.TestCase):
    def test_names(self):
        for text, nick, want in [("jari: hi", "jari", True), ("hi JARI", "jari", True), ("jarilehtinen", "jari", False),
                                 ("jari-: hi", "jari-", True), ("hi jari-x", "jari", False), ("[m]e there", "[m]e", True),
                                 ("@jari, look", "jari", True), ("", "jari", False), ("jari", "", False)]:
            self.assertEqual(want, mention.names(text, nick), (text, nick))

    def test_kind(self):
        me = ("aurora", "aurora_")
        self.assertEqual("mention", mention.kind("#a", "bob", "aurora_: hi", me, chan))
        self.assertEqual("", mention.kind("#a", "bob", "hello all", me, chan))
        self.assertEqual("message", mention.kind("aurora", "bob", "anything", me, chan))
        self.assertEqual("", mention.kind("bob", "aurora", "my own, from the phone", me, chan))
        self.assertEqual("", mention.kind("aurora", "NickServ", "aurora is registered", me, chan))
        self.assertEqual("", mention.kind("aurora", "irc.example.net", "server notice", me, chan))

    def test_body_is_one_plain_line(self):
        self.assertEqual("a b c", mention.body("a\nb\t c"))
        self.assertEqual(mention.TEXT_MAX, len(mention.body("x" * 1000)))


class HubconfTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_hub_json(self):
        self.assertIsNone(hubconf.hub(self.tmp))
        hubconf.write("hub.json", {"host": "hub.t.ts.net", "user": "me", "password": "p"}, self.tmp)
        h = hubconf.hub(self.tmp)
        self.assertEqual("tls:hub.t.ts.net:6697", hubconf.addr(h))
        self.assertEqual(0o600, os.stat(os.path.join(self.tmp, "hub.json")).st_mode & 0o777)

    def test_muted(self):
        self.assertEqual({"libera/#fedora"}, hubconf.set_muted("libera/#Fedora", True, self.tmp))
        self.assertEqual({"libera/#fedora"}, hubconf.muted(self.tmp))
        self.assertEqual(set(), hubconf.set_muted("libera/#fedora", False, self.tmp))

    def test_push_shared_only_when_changed(self):
        state = os.path.join(self.tmp, "state")
        base = os.path.join(self.tmp, "hub")
        self.assertFalse(hubconf.share_push(state, base))       # no Companion here
        os.makedirs(state)
        with open(os.path.join(state, "companion-vapid.pem"), "w") as f:
            f.write("PEM")
        with open(os.path.join(state, "companion-push.json"), "w") as f:
            json.dump({"phone": {"endpoint": "https://notify.nightdrive.sh/x"}}, f)
        self.assertTrue(hubconf.share_push(state, base))
        self.assertFalse(hubconf.share_push(state, base))
        got = json.load(open(os.path.join(base, "push", hubconf.host() + ".json")))
        self.assertEqual("PEM", got["key"])
        # The last phone gone: the file goes, so the Hub stops notifying it (the review's #2)
        with open(os.path.join(state, "companion-push.json"), "w") as f:
            json.dump({}, f)
        self.assertTrue(hubconf.share_push(state, base))
        self.assertFalse(os.path.exists(os.path.join(base, "push", hubconf.host() + ".json")))

    def test_host_tells_two_default_installs_apart(self):
        import re
        self.assertRegex(hubconf.host(), r"^[A-Za-z0-9_-]+(-[0-9a-f]{8})?$")
        if os.path.exists("/etc/machine-id"):
            self.assertTrue(re.search(r"-[0-9a-f]{8}$", hubconf.host()))

    def test_move_without_soju_here_marks_nothing(self):
        import move
        home = os.path.join(self.tmp, "chat")
        os.makedirs(os.path.join(home, "soju"))
        open(os.path.join(home, "soju", "soju.db"), "w").close()
        old = os.environ.get("CHAT_BIN")
        os.environ["CHAT_BIN"] = self.tmp
        try:
            import soju_service
            real = soju_service.CACHE_BIN
            soju_service.CACHE_BIN = self.tmp
            with unittest.mock.patch("shutil.which", return_value=None):
                with self.assertRaises(RuntimeError):
                    move.move(home, "tls:hub:6697", "me", "pw")
        finally:
            soju_service.CACHE_BIN = real
            if old is None:
                os.environ.pop("CHAT_BIN", None)
            else:
                os.environ["CHAT_BIN"] = old
        self.assertTrue(move.needed(home))


if __name__ == "__main__":
    unittest.main()
