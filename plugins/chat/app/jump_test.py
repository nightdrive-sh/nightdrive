#!/usr/bin/env python3
"""⌘K's menu (#5208, Jump.js): the unread first (those naming the user before the rest), then the most recent, the one
open last; a name matching nothing leads to Find a channel. Jump.js is QML's JavaScript (.pragma library); it runs
here in node, its pragma line left out.

    .github/ci/check.py --test plugins/chat/app/jump_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "Jump.js"


def run(call):
    src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
    with tempfile.TemporaryDirectory() as d:
        prog = Path(d) / "run.js"
        prog.write_text(src + "\nprocess.stdout.write(JSON.stringify(" + call + "))\n", encoding="utf-8")
        return json.loads(subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True,
                                         env={"PATH": os.environ.get("PATH", "")}).stdout)


def conv(cid, unread=0, mentions=0, last="", person=False):
    return {"id": cid, "name": cid, "person": person, "networkName": "Libera", "unread": unread,
            "mentions": mentions, "last": last}


@unittest.skipUnless(NODE, "no node")
class Order(unittest.TestCase):
    def test_unread_then_recent_open_last(self):
        convs = [conv("#old", last="2026-12-01T10:00:00Z"), conv("#open", unread=4, last="2026-12-15T10:00:00Z"),
                 conv("#new", last="2026-12-14T10:00:00Z"), conv("#quiet"),
                 conv("#busy", unread=2, last="2026-12-02T10:00:00Z"),
                 conv("otso", unread=1, mentions=1, last="2026-12-01T09:00:00Z", person=True)]
        rows = run(f"rows({json.dumps(convs)}, '#open')")
        self.assertEqual(["otso", "#busy", "#new", "#old", "#quiet", "#open"], [r["id"] for r in rows])

    def test_row_tells_network_count_and_kind(self):
        rows = run(f"rows({json.dumps([conv('otso', unread=5, mentions=2, person=True), conv('#rust')])}, '')")
        self.assertEqual({"text": "otso", "id": "otso", "glyph": "user", "loud": True, "detail": "Libera  ·  2"}, rows[0])
        self.assertEqual("Libera", rows[1]["detail"])
        self.assertEqual("hash", rows[1]["glyph"])
        self.assertFalse(rows[1]["loud"])


@unittest.skipUnless(NODE, "no node")
class Finding(unittest.TestCase):
    ITEMS = [{"text": "#rust"}, {"text": "otso"}]

    def test_nothing_while_a_row_matches(self):
        self.assertEqual([], run(f"finding('RUS', {json.dumps(self.ITEMS)})"))
        self.assertEqual([], run(f"finding('  ', {json.dumps(self.ITEMS)})"))

    def test_a_name_joined_nowhere_finds_it(self):
        rows = run(f"finding(' #fedora ', {json.dumps(self.ITEMS)})")
        self.assertEqual(1, len(rows))
        self.assertEqual("#fedora", rows[0]["find"])
        self.assertEqual("Find “#fedora”…", rows[0]["text"])


if __name__ == "__main__":
    unittest.main()
