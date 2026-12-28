"""The Ask service's copy and a Hub that changed (#4679): set up again (a new id) or moved (another address), against
the Hub in memory. Restarting the service as it was takes neither; `ask on` again (a new --hub, --hub-id) takes both.
A turn whose sync fails says so in the conversation and tells Claude.

    .github/ci/check.py --test config/hub/ask/joined_test.py
"""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "hub/lib"))
import copysync  # noqa: E402
import joined  # noqa: E402
import server  # noqa: E402
import server_test  # noqa: E402
import testhub  # noqa: E402
import turn  # noqa: E402


class JoinedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.home = root / "home"
        self.home.mkdir()
        self.claude = root / "claude"
        self.claude.write_text(server_test.FAKE_CLAUDE)
        self.claude.chmod(0o755)
        self.state = self.home / ".local/state/nightdrive/ask"
        self.state.mkdir(parents=True)
        self.hubs = []

    def tearDown(self):
        for h in self.hubs:
            h.stop()
        self.tmp.cleanup()

    def hub(self):
        h = testhub.TestHub()
        self.hubs.append(h)
        return h

    def joined(self):
        return json.loads((self.home / ".config/nightdrive/hub.json").read_text())

    def runner(self, url, hub_id):
        return turn.Runner(self.home, self.claude, self.state, hub=url, hub_id=hub_id)

    def prepare(self, url, hub_id=None):
        """The service's start: its home, and the first sync's join"""
        server.prepare(self.home)
        return joined.ensure(self.home, url, hub_id, env=turn.child_env(self.home, None))

    def turn(self, runner, prompt):
        """The new lines of the conversation's events, and the system prompt Claude was given."""
        cid = "c-%d" % len(list(self.state.iterdir()))
        self.assertTrue(runner.start(cid, prompt))
        runner.thread.join(60)
        lines = [json.loads(x) for x in (self.state / cid / "events.jsonl").read_text().splitlines()]
        argv = next(x["argv"] for x in lines if x.get("type") == "system")
        return lines, argv[argv.index("--append-system-prompt") + 1]

    @staticmethod
    def notices(lines):
        return "".join(x["event"]["delta"]["text"] for x in lines
                       if x.get("nightdrive") == "sync" and x["event"]["type"] == "content_block_delta")

    def test_hub_set_up_again_then_moved(self):
        a = self.hub()
        first = a.mem.server_id
        self.assertIsNone(self.prepare(a.url, first))
        self.assertEqual(self.joined(), {"url": a.url, "server": first})
        runner = self.runner(a.url, first)
        lines, system = self.turn(runner, "hello")
        self.assertEqual(self.notices(lines), "")
        self.assertNotIn("Syncing with the Hub failed", system)

        # Restored from a backup: a new id. The service started again as it was doesn't take it (#4348), and a turn
        # says why, in the conversation and to Claude
        a.replace()
        self.prepare(a.url, first)
        self.assertEqual(self.joined()["server"], first)
        self.assertIn("another Hub answers", runner.sync())
        # Nor does a unit that names the old id at the address (the join looks, as hub.json says another)
        hub_json = self.home / ".config/nightdrive/hub.json"
        hub_json.write_text(json.dumps({"url": a.url, "server": None}))
        self.assertIn("Another Hub answers", self.prepare(a.url, first))
        hub_json.write_text(json.dumps({"url": a.url, "server": first}))
        lines, system = self.turn(runner, "what's due")
        said = self.notices(lines)
        self.assertIn("Couldn't sync with the Hub first", said)
        self.assertIn("ask on", said)
        self.assertIn("What Claude changed hasn't reached the Hub yet", said)
        self.assertIn("Syncing with the Hub failed", system)
        self.assertEqual(lines[-1]["type"], "nightdrive_end")
        self.assertEqual(lines[-1]["status"], "done", "the answer stands; the notice comes with it")

        # `ask on` again: the id the computer now syncs with
        self.assertIsNone(self.prepare(a.url, a.mem.server_id))
        self.assertEqual(self.joined(), {"url": a.url, "server": a.mem.server_id})
        runner = self.runner(a.url, a.mem.server_id)
        self.assertIsNone(runner.sync())
        lines, system = self.turn(runner, "again")
        self.assertEqual(self.notices(lines), "")

        # Another address (the Hub moved): the old one still answers, but `ask on` named the new one
        b = self.hub()
        runner = self.runner(b.url, b.mem.server_id)
        self.assertIsNone(runner.sync(), "a turn joins it too, as a start would")
        self.assertEqual(self.joined(), {"url": b.url, "server": b.mem.server_id})

    def test_hub_out_of_reach(self):
        a = self.hub()
        url, sid = a.url, a.mem.server_id
        a.stop()
        self.hubs.remove(a)
        self.assertIn("doesn't answer", self.prepare(url, sid))
        self.assertFalse((self.home / ".config/nightdrive/hub.json").exists())
        lines, system = self.turn(self.runner(url, sid), "hello")
        self.assertIn("Couldn't sync with the Hub first", self.notices(lines))
        self.assertIn("Syncing with the Hub failed", system)

    def test_unit_without_hub_id(self):
        # A unit from before --hub-id: joins once, and keeps what it has after that
        a = self.hub()
        self.assertIsNone(self.prepare(a.url))
        a.replace()
        self.assertIsNone(self.prepare(a.url))
        self.assertNotEqual(self.joined()["server"], a.mem.server_id)

    def test_a_long_first_sync(self):
        """3 GB doesn't come within a turn's wait (#6180): the turn goes on and says so, and the sync goes on beside it"""
        a = self.hub()
        server.prepare(self.home)
        runner = self.runner(a.url, a.mem.server_id)
        gate = threading.Event()
        self.addCleanup(gate.set)
        real = joined.ensure

        def slow(*args, **kw):
            gate.wait(60)
            return real(*args, **kw)
        with mock.patch.object(joined, "ensure", slow), mock.patch.object(copysync, "FIRST_WAIT", 0.1):
            first = runner.copy.begin()
            lines, system = self.turn(runner, "hello")
            said = self.notices(lines)
            self.assertIn("first sync with the Hub is still under way, so this answer may miss", said)
            self.assertIn("hasn't reached the Hub yet: the first sync", said)
            self.assertNotIn("Couldn't sync", said)
            self.assertIn("first sync with the Hub is still under way", system)
            self.assertNotIn("Syncing with the Hub failed", system)
            self.assertIs(runner.copy.begin(), first, "one first sync, however many turns")
            gate.set()
            first.join(60)
        self.assertTrue(runner.copy.fetched())
        self.assertIsNone(runner.copy.begin())
        lines, _ = self.turn(runner, "again")
        self.assertEqual(self.notices(lines), "")
        # A service started again goes on from a copy that is there, without a first sync
        self.assertIsNone(self.runner(a.url, a.mem.server_id).copy.begin())

    def test_a_change_beside_the_first_sync(self):
        """What Claude changes in an app the first sync has gone through already reaches the Hub all the same, whether
        the first sync ends within the turn's wait or after it"""
        real = joined.ensure
        for wait in (0.1, 30):
            with self.subTest(wait=wait):
                a = self.hub()
                server.prepare(self.home)
                runner = self.runner(a.url, a.mem.server_id)
                through, gate = threading.Event(), threading.Event()
                self.addCleanup(gate.set)

                def slow(*args, **kw):
                    why = real(*args, **kw)
                    through.set()
                    gate.wait(60)       # the later apps, still fetched
                    return why
                with mock.patch.object(joined, "ensure", slow), mock.patch.object(copysync, "FIRST_WAIT", wait):
                    first = runner.copy.begin()
                    self.assertTrue(through.wait(60))
                    name = "Claude %s.md" % wait
                    (self.home / "Notes").mkdir(exist_ok=True)
                    (self.home / "Notes" / name).write_text("# Added\n")
                    if wait > 1:
                        threading.Timer(0.3, gate.set).start()
                        self.assertIsNone(runner.sync())
                    else:
                        self.assertEqual(runner.sync(), copysync.FIRST)
                        gate.set()
                    first.join(60)
                self.assertIn(name, a.live("notes"))

    def test_sync_failure(self):
        self.assertIsNone(copysync.sync_failure(0, json.dumps({"state": "ok"}), ""))
        self.assertIsNone(copysync.sync_failure(0, "", ""), "another sync held the lock")
        self.assertIn("out of reach", copysync.sync_failure(0, json.dumps({"state": "offline", "error": "x"}), ""))
        self.assertIn("ask on", copysync.sync_failure(1, json.dumps({"state": "hub_changed", "url": "u"}), ""))
        self.assertEqual(copysync.sync_failure(1, json.dumps({"state": "error", "error": "Tasks: full"}), ""),
                         "Tasks: full")
        self.assertEqual(copysync.sync_failure(1, "", "Traceback\nBoom\n"), "Boom")


if __name__ == "__main__":
    os.environ.pop("CREDENTIALS_DIRECTORY", None)
    unittest.main()
