#!/usr/bin/env python3
"""A conversation's messages searched (#5534, Found.js): the word marked in a hit's text (and nothing else made
markup), the demo's own search, the row a hit is on among the lines drawn, and a found page merged in time order.
Found.js is QML's JavaScript (.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/chat/app/found_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "Found.js"


def run(call):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True,
                                         env={"PATH": os.environ.get("PATH", "")}).stdout)


def line(i, text="", who="bob", kind="msg"):
    return {"id": str(i), "time": f"2026-12-20T10:00:{i:02d}.000Z", "from": who, "text": text or f"line {i}", "kind": kind}


@unittest.skipUnless(NODE, "no node")
class FoundTest(unittest.TestCase):
    def test_marked(self):
        got = run('marked("A Kumquat <b>and</b> kumquats & more", "kumquat", "#ff0000")')
        self.assertEqual('A <b><font color="#ff0000">Kumquat</font></b> &lt;b&gt;and&lt;/b&gt; '
                         '<b><font color="#ff0000">kumquat</font></b>s &amp; more', got)

    def test_two_words_overlapping(self):
        got = run('marked("abcdef", "abcd cde", "#000000")')
        self.assertEqual('<b><font color="#000000">abcd</font></b><b><font color="#000000">e</font></b>f', got)

    def test_local_newest_first_messages_only(self):
        lines = [line(1, "a kumquat"), line(2, "nothing"), line(3, "", kind="join"), line(4, "KUMQUAT pie")]
        got = run(f'local({json.dumps(lines)}, " kumquat ")')
        self.assertEqual(["4", "1"], [m["id"] for m in got])
        self.assertEqual([], run(f'local({json.dumps(lines)}, "  ")'))

    def test_row_of_a_hit(self):
        rows = [{"type": "day", "key": "day|x", "time": "2026-12-20T10:00:00.000Z"},
                {"type": "msg", "key": "msg|2026-12-20T10:00:01.000Z|bob|msg|line 1", "time": "2026-12-20T10:00:01.000Z"},
                {"type": "msg", "key": "msg|2026-12-20T10:00:05.000Z|ann|msg|line 5", "time": "2026-12-20T10:00:05.000Z"}]
        self.assertEqual(2, run(f'rowOf({json.dumps(rows)}, {json.dumps(line(5, who="ann"))})'))
        self.assertEqual(1, run(f'rowOf({json.dumps(rows)}, {json.dumps(line(3))})'))      # in bob's burst
        self.assertEqual(-1, run(f'rowOf({json.dumps(rows)}, {{"time": "2026-12-19T00:00:00.000Z", "from": "x"}})'))

    def test_merge_in_time_order_once(self):
        a = [line(1), line(2), line(5), line(6)]
        b = [line(3), line(4), line(5), line(7)]
        got = run(f'merge({json.dumps(a)}, {json.dumps(b)})')
        self.assertEqual(["1", "2", "3", "4", "5", "6", "7"], [m["id"] for m in got])


if __name__ == "__main__":
    unittest.main()
