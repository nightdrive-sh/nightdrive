#!/usr/bin/env python3
"""Tests for Logs' sources (sources.py) and file reading (filelog.py) in a throwaway home: Laravel's logs found under
~/Projects, a daily log as one source, the user's files in logs.json, reading a big file's tail, and following a file
through its rotation with `logs show -f`. No journal and no bus are touched."""
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import filelog  # noqa: E402
import sources  # noqa: E402


class SourcesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME")}
        os.environ["HOME"] = self.tmp
        os.environ.pop("XDG_CONFIG_HOME", None)
        self.logs = os.path.join(self.tmp, "Projects", "shop", "storage", "logs")
        os.makedirs(self.logs)

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp)

    def touch(self, path, text="x\n", age=0):
        with open(path, "w") as f:
            f.write(text)
        t = time.time() - age
        os.utime(path, (t, t))
        return path

    def test_laravel_logs_are_found_and_a_daily_log_is_one_source(self):
        self.touch(os.path.join(self.logs, "laravel.log"))
        self.touch(os.path.join(self.logs, "laravel-2026-12-04.log"), "old\n", age=86400)
        newest = self.touch(os.path.join(self.logs, "laravel-2026-12-05.log"), "new\n")
        rows = sources.file_sources(added=[])
        self.assertEqual([r["id"] for r in rows], ["file:~/Projects/shop/storage/logs/laravel-*.log",
                                                   "file:~/Projects/shop/storage/logs/laravel.log"])
        self.assertEqual([r["title"] for r in rows], ["shop · laravel-….log", "shop · laravel.log"])
        self.assertEqual(filelog.resolve(rows[0]["path"]), newest)

    def test_added_files_are_kept_and_removed(self):
        mine = self.touch(os.path.join(self.tmp, "app.log"))
        self.assertEqual(sources.add(mine), ("~/app.log", True))
        self.assertEqual(sources.add("~/app.log"), ("~/app.log", False))
        with open(os.path.join(self.tmp, ".config", "nightdrive", "logs.json")) as f:
            self.assertEqual(json.load(f), {"files": ["~/app.log"]})
        row = [r for r in sources.file_sources() if r["id"] == "file:~/app.log"][0]
        self.assertEqual(row["added"], "~/app.log")
        with self.assertRaises(ValueError):
            sources.add(os.path.join(self.tmp, "nothing.log"))
        self.assertTrue(sources.remove("file:~/app.log"))
        self.assertFalse(sources.remove("~/app.log"))
        self.assertEqual(sources.load(), [])

    def test_a_discovered_file_also_added_can_be_removed(self):
        log = self.touch(os.path.join(self.logs, "laravel.log"))
        sources.add(log)
        rows = sources.file_sources()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["added"], "~/Projects/shop/storage/logs/laravel.log")

    def test_listing_order_and_kinds(self):
        rows = sources.listing(["a.service", "nightdrive-mail-sync.service"], added=[], web=[])
        self.assertEqual([r["id"] for r in rows], ["journal:nightdrive-mail-sync.service", "journal:user",
                                                   "journal:a.service", "journal:system", "signals"])
        self.assertEqual([r["kind"] for r in rows], ["journal"] * 4 + ["signals"])
        self.assertEqual(sources.kind_of("file:/x"), "file")
        for bad in ("file:", "lxc:x", "nothing"):
            with self.assertRaises(ValueError):
                sources.kind_of(bad)

    def test_a_broken_logs_json_isnt_written_over(self):
        # Read as empty, the next add wrote over it and the user's sources were gone (#4805)
        mine = self.touch(os.path.join(self.tmp, "app.log"))
        conf = os.path.join(self.tmp, ".config", "nightdrive", "logs.json")
        os.makedirs(os.path.dirname(conf))
        self.touch(conf, '{"files": ["~/kept.log"],')
        self.assertEqual(sources.load(), [])
        with self.assertRaises(ValueError):
            sources.add(mine)
        with open(conf) as f:
            self.assertEqual(f.read(), '{"files": ["~/kept.log"],')


class TailTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    touch = SourcesTest.touch

    def test_a_big_files_tail_reads_back_as_far_as_needed(self):
        path = os.path.join(self.tmp, "big.log")
        with open(path, "w") as f:
            for i in range(20000):
                f.write(f"[2026-12-05 10:{i // 600 % 60:02d}:{i // 10 % 60:02d}] local.{'ERROR' if i % 1000 == 0 else 'INFO'}: "
                        f"row {i}\n")
        old = filelog.FIRST_CHUNK
        filelog.FIRST_CHUNK = 4096   # several reads back before 5 errors are found
        try:
            rows = filelog.tail(path, "file:big", 5, keep=lambda e: e["level"] == "error")
        finally:
            filelog.FIRST_CHUNK = old
        self.assertEqual([e["message"] for e in rows], [f"row {i}" for i in (15000, 16000, 17000, 18000, 19000)])
        self.assertEqual([e["message"] for e in filelog.tail(path, "file:big", 2)], ["row 19998", "row 19999"])

    def test_rows_read_up_to_a_byte_and_followed_from_it(self):
        # A line written between the rows shown and tail starting isn't lost (#4805); one half written waits for tail
        path = self.touch(os.path.join(self.tmp, "app.log"), "2026-12-05 10:00:00 INFO one\n2026-12-05 10:00:01 INFO tw")
        end = filelog.line_end(path)
        self.assertEqual(end, len("2026-12-05 10:00:00 INFO one\n"))
        self.assertEqual([e["message"] for e in filelog.tail(path, "file:x", 10, end=end)], ["INFO one"])
        self.assertEqual(filelog.tail_argv(path, offset=end), ["tail", "-F", "-c", f"+{end + 1}", "--", path])
        self.assertEqual(filelog.tail_argv(path, from_start=True, offset=end)[2:4], ["-n", "+1"])

    @unittest.skipUnless(shutil.which("tail"), "needs tail (coreutils)")
    def test_following_from_an_offset_reads_what_came_meanwhile(self):
        import threading
        path = self.touch(os.path.join(self.tmp, "app.log"), "2026-12-05 10:00:00 INFO before\n")
        end = filelog.line_end(path)
        with open(path, "a") as f:
            f.write("2026-12-05 10:00:01 ERROR meanwhile\n")
        got, stop = [], threading.Event()

        def emit(e):
            got.append(e["message"])
            stop.set()
        t = threading.Thread(target=filelog.follow, args=(path, "file:x", emit),
                             kwargs={"path": path, "stop": stop, "every": 0.2, "offset": end}, daemon=True)
        t.start()
        t.join(10)
        self.assertEqual(got, ["ERROR meanwhile"])

    @unittest.skipUnless(shutil.which("tail"), "needs tail (coreutils)")
    def test_following_goes_on_through_rotation(self):
        path = os.path.join(self.tmp, "app.log")
        with open(path, "w") as f:
            f.write("2026-12-05 10:00:00 INFO before\n")
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.tmp}
        proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "cli.py"), "show", "file:" + path, "-f",
                                 "--json"], stdout=subprocess.PIPE, env=env)
        got = []

        def read(limit):
            """The next row, waited for at most limit seconds (each is flushed as it comes)"""
            if select.select([proc.stdout], [], [], limit)[0]:
                line = proc.stdout.readline()
                if line:
                    got.append(json.loads(line)["message"])
        try:
            read(10)
            time.sleep(1.0)                # tail starts after the rows there were
            with open(path, "a") as f:
                f.write("2026-12-05 10:00:01 ERROR first file\n")
            read(10)
            os.rename(path, path + ".1")   # as logrotate does
            with open(path, "w") as f:
                f.write("2026-12-05 10:00:02 WARN after rotation\n")
            read(20)                       # at once with inotify; on a container's overlayfs tail polls, ~6 s
        finally:
            proc.terminate()
            proc.communicate(timeout=5)
        self.assertEqual(got, ["INFO before", "ERROR first file", "WARN after rotation"])


if __name__ == "__main__":
    unittest.main()
