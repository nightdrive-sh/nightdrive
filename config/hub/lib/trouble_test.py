"""The parts of a sync that meet an error, run here with a folder of their own (trouble.py, #4676): a file that goes
between the look and the read, a conflict's copy made once, a full disk, the status after a bug, and the live service's
threads. trouble_sync_test.py has the same between two devices.

    .github/ci/check.py --test config/hub/lib/trouble_test.py
"""
import errno
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apps  # noqa: E402
import cli  # noqa: E402
import client as hubclient  # noqa: E402
import live  # noqa: E402
import manifest as mf  # noqa: E402
import settings  # noqa: E402
import sync  # noqa: E402
import testhub  # noqa: E402
import trouble  # noqa: E402


class Plain(apps.Rule):
    name = "plain"

    def __init__(self, folder):
        self.folder, self.copies = folder, []

    def root(self):
        return self.folder

    def keep_both(self, path, data):
        self.copies.append(data)
        return super().keep_both(path, data)


class Here(unittest.TestCase):
    """A throwaway home in this process, joined to a Hub in memory."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hub-trouble-")
        self.env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp + "/config",
                                                "XDG_STATE_HOME": self.tmp + "/state"})
        self.env.start()
        self.hub = testhub.TestHub()
        self.client = hubclient.Client(self.hub.url)
        self.rule = Plain(self.tmp + "/files")
        os.makedirs(self.rule.folder)
        settings.save_config(self.hub.url, self.hub.mem.server_id)

    def tearDown(self):
        self.client.close()
        self.hub.stop()
        self.env.stop()
        shutil.rmtree(self.tmp)

    def write(self, name, data):
        with open(os.path.join(self.rule.folder, name), "wb") as f:
            f.write(data)

    def on_hub(self, name, data):
        """Another device's write."""
        st = self.client.get("plain", name)
        self.client.put("plain", name, data, st.version, mf.data_hash(data))

    def sync(self, cls=sync.Sync):
        return cls(self.client, self.rule).run(self.hub.mem.server_id)


class SyncTest(Here):
    def test_deleted_between_the_scan_and_the_read(self):
        class Racing(sync.Sync):
            def push_one(self, path, h):
                if path == "a":
                    os.unlink(self.rule.full(path))
                return super().push_one(path, h)
        self.write("a", b"a")
        self.write("b", b"b")
        rep = self.sync(Racing)
        self.assertEqual((rep.sent, rep.skipped), (1, {}))
        self.assertEqual(self.hub.live("plain"), {"b": b"b"})

    def test_deleted_between_the_look_and_the_read_of_a_pull(self):
        class Racing(sync.Sync):
            def read(self, path):
                if os.path.exists(self.rule.full(path)):
                    os.unlink(self.rule.full(path))
                return super().read(path)
        self.write("a", b"a")
        self.sync()
        self.write("a", b"mine")
        self.on_hub("a", b"theirs")
        self.assertEqual(self.sync(Racing).skipped, {})
        with open(self.rule.full("a"), "rb") as f:
            self.assertEqual(f.read(), b"theirs")

    def test_a_conflicts_copy_is_made_once(self):
        class Stuck(sync.Sync):
            def write(self, path, data, expect):
                raise PermissionError(errno.EPERM, "Operation not permitted")     # an immutable file
        self.write("a", b"a")
        self.sync()
        self.write("a", b"mine")
        self.on_hub("a", b"theirs")
        for _ in range(3):
            self.assertEqual(self.sync(Stuck).skipped, {"a": "Operation not permitted"})
        self.assertEqual(self.rule.copies, [b"mine"])
        self.assertEqual(self.hub.live("plain"), {"a": b"theirs"})      # nor pushed over the Hub's
        self.sync()
        self.assertEqual(self.rule.copies, [b"mine"])
        with open(self.rule.full("a"), "rb") as f:
            self.assertEqual(f.read(), b"theirs")
        self.assertEqual(mf.Manifest("plain").held, {})

    def test_a_merge_that_breaks_on_one_file(self):
        self.write("a", b"a")
        self.sync()
        self.write("a", b"mine")
        self.write("b", b"b")
        self.on_hub("a", b"theirs")
        self.rule.merges_without_base = True
        self.rule.merge = lambda *a: {}["no such field"]
        rep = self.sync()
        self.assertEqual((rep.sent, rep.skipped), (1, {"a": "KeyError: 'no such field'"}))

    def test_a_full_disk_stops_where_it_was(self):
        self.on_hub("a", b"a")
        self.on_hub("b", b"b")
        with mock.patch.object(sync.Sync, "write", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            with self.assertRaises(OSError):
                self.sync()
        self.assertEqual((mf.Manifest("plain").cursor, mf.Manifest("plain").held), (0, {}))
        self.sync()
        self.assertEqual(sorted(os.listdir(self.rule.folder)), ["a", "b"])

    def test_the_hub_away_keeps_whats_held(self):
        os.makedirs(self.rule.full("a"))
        self.on_hub("a", b"a")
        self.sync()
        self.assertEqual(list(mf.Manifest("plain").held), ["a"])
        os.rmdir(self.rule.full("a"))
        with mock.patch.object(hubclient.Client, "get", side_effect=hubclient.Offline("away")):
            with self.assertRaises(hubclient.Offline):
                self.sync()
        self.assertEqual(list(mf.Manifest("plain").held), ["a"])
        self.assertEqual(self.sync().fetched, 1)

    def test_a_file_whose_content_the_hub_lost_is_skipped(self):
        # The Hub answers 500 damaged to a read of a file whose history file is gone, and serves the rest (#4681)
        self.on_hub("a", b"a")
        self.on_hub("b", b"b")
        get = hubclient.Client.get

        def lost(client, coll, path):
            if path == "a":
                raise hubclient.HubError(500, "damaged", "This file's content is lost on the Hub")
            return get(client, coll, path)
        with mock.patch.object(hubclient.Client, "get", lost):
            rep = self.sync()
        self.assertEqual((rep.fetched, list(rep.skipped)), (1, ["a"]))
        self.assertEqual(os.listdir(self.rule.folder), ["b"])
        self.assertEqual(self.sync().fetched, 1)        # held, and taken once the Hub has it again

    def test_another_hub_error_still_stops_the_sync(self):
        self.on_hub("a", b"a")
        with mock.patch.object(hubclient.Client, "get",
                               side_effect=hubclient.HubError(500, "internal", "The Hub failed: try again")):
            with self.assertRaises(hubclient.HubError):
                self.sync()

    def test_a_path_of_the_hubs_that_isnt_text(self):
        self.on_hub("b", b"b")
        with self.hub.mem.lock:
            f = self.hub.mem.files[("plain", "b")]
            self.hub.mem.files[("plain", "\ud800")] = dict(f, version=f["version"] + 1)
        for _ in range(2):
            self.assertEqual(list(self.sync().skipped), ["\\ud800"])
        self.assertEqual(os.listdir(self.rule.folder), ["b"])


class StatusTest(Here):
    def status(self):
        return settings.read_json(settings.status_file())

    def test_a_bug_is_in_the_status(self):
        settings.write_json(settings.status_file(), {"state": "ok", "last_ok": "before"})
        with mock.patch.object(apps, "rules", side_effect=UnicodeEncodeError("utf-8", "\udce9", 0, 1, "no")), \
                mock.patch.object(cli.traceback, "print_exception") as said:
            self.assertEqual(cli.run_sync()["state"], "error")
        self.assertEqual(said.call_count, 1)
        st = self.status()
        self.assertEqual((st["state"], st["last_ok"]), ("error", "before"))
        self.assertIn("UnicodeEncodeError", st["error"])

    def test_one_app_that_fails_leaves_the_next(self):
        self.write("a", b"a")

        class Broken(Plain):
            name = "broken"

            def root(self):
                raise OSError(errno.EIO, "Input/output error")
        with mock.patch.object(apps, "rules", return_value={"broken": Broken(""), "plain": self.rule}):
            st = cli.run_sync()
        self.assertEqual((st["state"], st["error"]), ("error", "Broken: Input/output error"))
        self.assertEqual(st["collections"]["plain"]["sent"], 1)

    def test_the_hub_away_stops_them_all(self):
        with mock.patch.object(apps, "rules", return_value={"one": self.rule, "two": self.rule}), \
                mock.patch.object(sync.Sync, "run", side_effect=hubclient.Offline("away")) as run:
            self.assertEqual(cli.run_sync()["state"], "offline")
        self.assertEqual(run.call_count, 1)

    def test_another_sync_leaves_the_status(self):
        with settings.Lock(), self.assertRaises(settings.Busy):
            cli.run_sync()
        self.assertIsNone(self.status())

    def test_many_skipped_are_named_in_part(self):
        rep = sync.Report("notes")
        for i in range(8):
            rep.skip("%d.md" % i, "Permission denied")
        line = cli.summary(rep.as_json())
        self.assertTrue(line.startswith("8 skipped: 0.md (Permission denied), 1.md"), line)
        self.assertTrue(line.endswith("4.md (Permission denied), 3 more"), line)


class LiveTest(Here):
    def setUp(self):
        super().setUp()
        self.stop = threading.Event()
        self.syncer = mock.Mock(busy=False)
        self.said = []
        for p in (mock.patch.object(live, "log", self.said.append), mock.patch.object(live, "RETRY", (0.1,))):
            p.start()
            self.addCleanup(p.stop)

    def until(self, check):
        end = time.monotonic() + 5
        while not check() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(check())

    def test_a_listener_goes_on_after_an_answer_that_isnt_json(self):
        self.hub.mem.garbage.add("plain")
        t = live.Listener("plain", self.rule, self.syncer, self.stop, wait=1)
        t.start()
        try:
            self.until(lambda: self.said)
            self.assertIn("plain: Not a Hub's answer", self.said[0])
            self.hub.mem.garbage.clear()
            self.until(lambda: t.fails == 0)
            self.syncer.request.reset_mock()
            self.on_hub("a", b"a")
            self.until(lambda: self.syncer.request.called)
        finally:
            self.stop.set()
            t.join(5)
        self.assertFalse(t.is_alive())

    def test_a_listener_goes_on_after_any_error(self):
        t = live.Listener("plain", self.rule, self.syncer, self.stop, wait=1)
        with mock.patch.object(live.mf, "Manifest", side_effect=PermissionError(errno.EACCES, "Permission denied")):
            t.start()
            self.until(lambda: len(self.said) > 1)
        self.until(lambda: t.fails == 0)
        self.stop.set()
        t.join(5)

    def test_the_watch_goes_on_after_an_app_that_fails(self):
        class Broken(Plain):
            def watcher(self):
                raise OSError(errno.EMFILE, "Too many open files")
        self.rule.watcher = lambda: mock.Mock(fd=0)
        w = live.Watch({"broken": Broken(self.rule.folder), "plain": self.rule}, self.syncer, self.stop)
        self.assertEqual([name for name, _, _ in w.watched], ["plain"])
        self.assertFalse(w.changed())
        with mock.patch.object(live.mf, "scan", side_effect=PermissionError(errno.EACCES, "Permission denied")):
            self.assertTrue(w.changed())        # a sync, which says what is wrong in the status
        self.assertEqual(self.said[-1], "plain: Permission denied")
        looks = []

        def look():
            looks.append(1)
            if len(looks) > 1:
                self.stop.set()
            raise PermissionError(errno.EACCES, "Permission denied")
        w.look = look
        w.run()
        self.assertEqual(len(looks), 2)


class WordsTest(unittest.TestCase):
    def test_whose_the_trouble_is(self):
        for e in (PermissionError(errno.EACCES, "x"), UnicodeEncodeError("utf-8", "x", 0, 1, "x"), KeyError("x"),
                  trouble.Outside("x")):
            self.assertTrue(trouble.of_a_file(e), e)
        for e in (hubclient.Offline("x"), hubclient.ServerChanged("x"), hubclient.protocol_error("x"),
                  OSError(errno.ENOSPC, "x")):
            self.assertFalse(trouble.of_a_file(e), e)

    def test_show(self):
        self.assertEqual([trouble.show(p) for p in ("ä/b.md", "caf\udce9.md", "\ud800", "")],
                         ["ä/b.md", "caf\\xe9.md", "\\ud800", "its folder"])


if __name__ == "__main__":
    unittest.main()
