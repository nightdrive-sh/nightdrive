#!/usr/bin/env python3
"""Tests for Logs under load and its errors (#4804): a long indented part folded in linear time and capped, a big file's
tail read back a piece at a time with only the rows that pass kept, a path with [ ] in it, a file only root may read,
--grep as text in the journal, a remote file that isn't there while following, and Inspect with Claude's request kept
under one argument's limit. Throwaway files only; ssh is a stand-in that runs the command here."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ask          # noqa: E402
import cli          # noqa: E402
import entry        # noqa: E402
import filelog      # noqa: E402
import journal      # noqa: E402
import sources      # noqa: E402

LOGS = os.path.join(HERE, "..", "bin", "logs")
FAKE_SSH = """#!/bin/bash
while [[ $1 != -- ]]; do shift; done
shift; shift
cd "$REMOTE_HOME" && exec sh -c "$1"
"""


class TraceTest(unittest.TestCase):
    def test_a_long_indented_part_is_linear_and_capped(self):
        lines = ["2026-12-09 10:00:00 ERROR a dump"] + [f'    {{"k": {i}, "v": "{"x" * 80}"}}' for i in range(40000)]
        t = time.monotonic()
        rows = filelog.parse_text("\n".join(lines), "plain", "file:x")
        self.assertLess(time.monotonic() - t, 1.0)
        self.assertEqual(len(rows), 1)
        trace = rows[0]["trace"].split("\n")
        self.assertEqual(len(trace), entry.TRACE_HEAD + 1 + entry.TRACE_TAIL)
        self.assertEqual(trace[0], lines[1])
        self.assertEqual(trace[entry.TRACE_HEAD], f"… {40000 - entry.TRACE_HEAD - entry.TRACE_TAIL} lines left out")
        self.assertEqual(trace[-1], lines[-1])

    def test_a_short_trace_is_whole_and_a_traceback_still_ends_in_its_error(self):
        rows = filelog.parse_text("10:00 ERROR failed\nTraceback (most recent call last):\n  File \"x\", line 1\n"
                                  "ValueError: bad\n10:01 INFO next", "plain", "file:x")
        self.assertEqual(rows[0]["trace"], "Traceback (most recent call last):\n  File \"x\", line 1\nValueError: bad")
        self.assertEqual(rows[1]["message"], "10:01 INFO next")


class TailTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = filelog.FIRST_CHUNK, filelog.MAX_PIECE, filelog.MAX_BACK

    def tearDown(self):
        filelog.FIRST_CHUNK, filelog.MAX_PIECE, filelog.MAX_BACK = self.old
        shutil.rmtree(self.tmp)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_pieces_give_the_rows_one_read_gives(self):
        out = []
        for i in range(3000):
            out.append(f"2026-12-09 10:{i // 60 % 60:02d}:{i % 60:02d} {'ERROR' if i % 7 == 0 else 'INFO'} row {i}")
            out += [f"    at frame {i}.{j}" for j in range(i % 5)] + (["ü" * 300] if i % 11 == 0 else [])
        path = self.write("mixed.log", "\n".join(out) + "\n")
        whole = filelog.parse_text("\n".join(out), "plain", "file:x")
        filelog.FIRST_CHUNK, filelog.MAX_PIECE = 1000, 4000     # many pieces, rows and UTF-8 cut at their edges
        for keep in (lambda e: True, lambda e: e["level"] == "error"):
            want = [e for e in whole if keep(e)]
            self.assertEqual(filelog.tail(path, "file:x", 10000, keep), want)
            self.assertEqual(filelog.tail(path, "file:x", 25, keep), want[-25:])

    def test_one_row_longer_than_the_pieces_and_a_line_longer_than_one(self):
        path = self.write("one.log", "2026-12-09 10:00:00 ERROR dump\n" + "    y\n" * 5000 + "z" * 9000 + "\n")
        filelog.FIRST_CHUNK, filelog.MAX_PIECE = 1000, 2000
        rows = filelog.tail(path, "file:x", 5)
        self.assertEqual([e["message"] for e in rows], ["ERROR dump", "z" * 9000])

    def test_a_timeless_end_takes_its_time_from_the_line_before_it(self):
        # From the review: a last piece with no time of its own gave its rows without one, and --since lost the newest
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 300))
        lines = [f"{stamp} INFO dump follows"] + [f"row {i} value={'v' * 20} status=ok" for i in range(3000)]
        path = self.write("timeless.log", "\n".join(lines) + "\n")
        filelog.FIRST_CHUNK, filelog.MAX_PIECE = 4096, 8192
        since = time.time() - 3600
        rows = filelog.tail(path, "file:x", 200, lambda e: entry.matches(e, since=since), since=since)
        self.assertEqual(rows[-1]["message"], "row 2999 value=" + "v" * 20 + " status=ok")
        self.assertEqual(len(rows), 200)

    def test_a_long_traceback_at_the_end_is_one_row(self):
        lines = ["2026-01-01 10:00:01 ERROR boom", "Traceback (most recent call last):"] + \
            [f'  File "/x/y{i}.py", line {i}, in f' for i in range(3000)] + ["ValueError: bad"]
        path = self.write("tb.log", "\n".join(lines) + "\n")
        filelog.FIRST_CHUNK, filelog.MAX_PIECE = 4096, 8192
        rows = filelog.tail(path, "file:x", 200)
        self.assertEqual([e["message"] for e in rows], ["ERROR boom"])
        self.assertTrue(rows[0]["trace"].endswith("ValueError: bad"))

    def test_a_filter_that_matches_nothing_keeps_no_rows(self):
        path = self.write("big.log", "".join(f"2026-12-09 10:00:{i % 60:02d} INFO request {i} handled\n"
                                             for i in range(60000)))   # ~2.4 MB
        filelog.FIRST_CHUNK, filelog.MAX_PIECE = 16384, 65536
        tracemalloc.start()
        try:
            rows = filelog.tail(path, "file:x", 200, keep=lambda e: "zzz" in e["message"])
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(rows, [])
        self.assertLess(peak, 2_000_000)   # every row kept was ~40 MB here

    def test_a_path_with_brackets_is_a_file_before_a_glob(self):
        os.makedirs(os.path.join(self.tmp, "[x]"))
        path = self.write("[x]/a.log", "INFO hi\n")
        self.assertEqual(filelog.resolve(path), path)
        self.assertIsNone(filelog.resolve(os.path.join(self.tmp, "[x]/b.log")))
        # added and listed as a file, not a glob that matches nothing (from the review)
        old = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = os.path.join(self.tmp, "config")
        try:
            self.assertEqual(sources.add(path), (sources.tidy(path), True))
            self.assertEqual([r["path"] for r in sources.file_sources(discover=[])], [sources.tidy(path)])
        finally:
            if old is None:
                del os.environ["XDG_CONFIG_HOME"]
            else:
                os.environ["XDG_CONFIG_HOME"] = old
        self.assertFalse(filelog.is_glob(path))
        self.assertTrue(filelog.is_glob(os.path.join(self.tmp, "[x]/*.log")))


class ErrorsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = {**os.environ, "HOME": self.tmp, "XDG_CONFIG_HOME": os.path.join(self.tmp, "config")}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def logs(self, *args):
        return subprocess.run([LOGS, *args], capture_output=True, text=True, env=self.env, timeout=30)

    @unittest.skipIf(os.geteuid() == 0, "root reads any file")
    def test_a_file_only_root_may_read_says_how(self):
        path = os.path.join(self.tmp, "secure.log")
        with open(path, "w") as f:
            f.write("INFO x\n")
        os.chmod(path, 0)
        p = self.logs("show", "file:" + path)
        self.assertEqual(p.returncode, 1)
        self.assertIn("only root may read it", p.stderr)
        self.assertIn("setfacl", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_journal_grep_is_text(self):
        argv = journal.argv("journal:user", grep="[globalshortcuts] (foo")
        pattern = argv[argv.index("-g") + 1]
        self.assertEqual(pattern, r"\[globalshortcuts\]\ \(foo")

    def test_a_command_that_finds_nothing_isnt_a_failure(self):
        self.assertEqual(cli.run_lines(["sh", "-c", "exit 1"], filelog.PlainParser("x")), [])
        with self.assertRaises(SystemExit):
            cli.run_lines(["sh", "-c", "echo Bad pattern >&2; exit 1"], filelog.PlainParser("x"))

    @unittest.skipUnless(shutil.which("tail"), "needs tail (coreutils)")
    def test_a_remote_file_that_isnt_there_fails_while_following(self):
        bin_dir, there = os.path.join(self.tmp, "bin"), os.path.join(self.tmp, "there")
        os.makedirs(bin_dir)
        os.makedirs(there)
        with open(os.path.join(bin_dir, "ssh"), "w") as f:
            f.write(FAKE_SSH)
        os.chmod(os.path.join(bin_dir, "ssh"), 0o755)
        self.env.update(PATH=bin_dir + os.pathsep + "/usr/bin:/bin", REMOTE_HOME=there)
        p = self.logs("show", "ssh:web1:file:missing.log", "-f")
        self.assertEqual(p.returncode, 1)
        self.assertIn("missing.log", p.stderr)


class AskTest(unittest.TestCase):
    def test_a_big_request_fits_one_argument(self):
        trace = "\n".join(f"#{i} /var/www/app/vendor/laravel/framework/src/Illuminate/Foo.php({i}): " + "x" * 80
                          for i in range(60))
        req = [{"time": "2026-12-09T10:00:00.000+02:00", "level": "error", "message": f"boom {i}", "trace": trace,
                "data": {"context": "y" * 30000}} for i in range(50)]
        entries, left_out = ask.fit(ask.masked(req))
        text = ask.prompt({"source": "file:x"}, entries, left_out)
        self.assertLess(len(text.encode()), 128 * 1024)
        self.assertGreater(left_out, 0)
        self.assertEqual(entries[-1]["message"], "boom 49")      # the latest kept
        self.assertIn(f"The {left_out} picked before them were left out", text)
        self.assertTrue(all(len(e["data"]) <= ask.MAX_FIELD + 2 for e in entries))

    def test_a_small_request_is_whole(self):
        entries, left_out = ask.fit(ask.masked([{"level": "error", "message": "a"}, {"level": "info", "message": "b"}]))
        self.assertEqual((len(entries), left_out), (2, 0))
        self.assertNotIn("left out", ask.prompt({}, entries, left_out))


if __name__ == "__main__":
    unittest.main()
