"""Chat's shared folder between two devices through a Hub (chat_rule.py, #5164), the Hub in memory (testhub.py):
hub.json written by `hub setup … chat on` on one computer reaches the other, as do the muted channels and each
computer's push file, all mode 600; nothing else in the folder goes, and a computer that never made the folder (never
opened Chat) gets nothing.

    .github/ci/check.py --test config/hub/lib/chat_sync_test.py
"""
import json
import os
import stat
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

FOLDER = ".local/share/nightdrive/chat-hub"


def write(dev, rel, text):
    p = os.path.join(dev.home, FOLDER, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def read(dev, rel):
    with open(os.path.join(dev.home, FOLDER, rel)) as f:
        return f.read()


class ChatSyncTest(unittest.TestCase):
    def setUp(self):
        hub = testhub.TestHub()
        self.url, self.stop_hub = hub.url, hub.stop
        self.a, self.b = devices.Device("a"), devices.Device("b")

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def on_hub(self):
        hub = hubclient.Client(self.url)
        live = {}
        try:
            for changes, _ in hub.changes("chat", 0):
                for c in changes:
                    live[c["path"]] = not c["deleted"]
        finally:
            hub.close()
        return sorted(p for p, alive in live.items() if alive)

    def test_the_hubs_soju_reaches_every_computer_that_has_chat(self):
        hub = {"host": "hub.tail1.ts.net", "port": 6697, "user": "me", "password": "secret"}
        write(self.a, "hub.json", json.dumps(hub))
        write(self.a, "settings.json", json.dumps({"muted": ["libera/#noisy"]}))
        write(self.a, "about.json", json.dumps({"about": "Builds keyboards"}))
        write(self.a, "push/a.json", json.dumps({"key": "PEM", "subs": {}}))
        write(self.a, "notes.txt", "not Chat's to share")
        write(self.a, "hub.json.123.tmp", "half written")
        self.a.run("join", self.url)
        self.b.run("join", self.url)
        self.a.sync()
        self.assertEqual(["about.json", "hub.json", "push/a.json", "settings.json"], self.on_hub())
        # b never opened Chat: no folder, nothing of Chat's
        self.b.sync()
        self.assertFalse(os.path.exists(os.path.join(self.b.home, FOLDER)))
        # Chat opened on b makes the folder: the next sync brings it all, the user's alone
        os.makedirs(os.path.join(self.b.home, FOLDER))
        self.b.sync()
        self.assertEqual(hub, json.loads(read(self.b, "hub.json")))
        self.assertEqual({"muted": ["libera/#noisy"]}, json.loads(read(self.b, "settings.json")))
        self.assertEqual({"about": "Builds keyboards"}, json.loads(read(self.b, "about.json")))
        for rel in ("hub.json", "settings.json", "about.json", "push/a.json"):
            self.assertEqual(0o600, stat.S_IMODE(os.stat(os.path.join(self.b.home, FOLDER, rel)).st_mode), rel)
        # chat off on a: hub.json gone from every computer, so each goes back to its own soju
        os.unlink(os.path.join(self.a.home, FOLDER, "hub.json"))
        self.a.sync()
        self.b.sync()
        self.assertFalse(os.path.exists(os.path.join(self.b.home, FOLDER, "hub.json")))


class AfterPullTest(unittest.TestCase):
    def test_hub_json_arriving_stops_the_own_soju(self):
        import tempfile
        from unittest import mock
        import chat_rule
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"CHAT_HUB_DIR": d}), \
                mock.patch.object(chat_rule, "stop_local") as stop:
            rule = chat_rule.ChatRule()
            self.assertEqual([], rule.after_pull(["settings.json"]))
            with open(os.path.join(d, "hub.json"), "w") as f:
                f.write("{}")
            rule.after_pull(["hub.json"])
            self.assertEqual(1, stop.call_count)


if __name__ == "__main__":
    unittest.main()
