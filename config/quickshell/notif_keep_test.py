#!/usr/bin/env python3
"""The notifications' list over Quickshell's crash or restart (NotifKeep.js, under Node), #5950: the rows come back as
they were, but nothing in them points to the process that is gone (its ids, its pictures), and another login's, an
expired one or a broken file's don't. The whole of it with a real crash: `nightdrive sandbox crash`."""

import json
import os
import shutil
import subprocess
import unittest

KEEP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "NotifKeep.js")
NODE = shutil.which("node")
RUN = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "")
const K = new Function(src + "; return { pack, unpack, lastUid }")()
const c = JSON.parse(fs.readFileSync(0, "utf8"))
const rows = K.unpack(c.text === undefined ? K.pack(c.from, c.rows, c.risk) : c.text, "now", 1000, c.crashed)
console.log(JSON.stringify({ rows, last: K.lastUid(rows) }))
"""
ROW = {"uid": 7, "nid": 3, "app": "Slack", "summary": "Anna", "body": "hi", "icon": "slack", "image": "", "preview": False,
       "expires": 0, "time": 500}


@unittest.skipUnless(NODE, "needs node")
class Keep(unittest.TestCase):
    def back(self, *rows, session="now", **more):
        case = {"from": session, "rows": rows, **more}
        p = subprocess.run([NODE, "-e", RUN, KEEP], input=json.dumps(case), capture_output=True, text=True, timeout=30, check=True)
        return json.loads(p.stdout)

    def test_the_row_as_it_was_but_for_the_servers_id(self):
        got = self.back(ROW, {**ROW, "uid": 5})
        self.assertEqual(got["rows"][0], {**ROW, "nid": 0})
        self.assertEqual(got["last"], 7, "new rows are numbered after the old ones")

    def test_a_picture_of_the_old_process_goes(self):
        pixels = {**ROW, "image": "image://qsimage/3/1", "preview": True}
        self.assertEqual(self.back(pixels)["rows"][0], {**ROW, "nid": 0})
        for there in ("image://icon/slack", "file:///tmp/shot.png", "/tmp/shot.png"):
            row = {**ROW, "image": there, "preview": True}
            self.assertEqual(self.back(row)["rows"][0], {**row, "nid": 0})

    def test_an_expired_one_goes(self):
        self.assertEqual([r["expires"] for r in self.back({**ROW, "expires": 900}, {**ROW, "expires": 1100})["rows"]], [1100])

    def test_rows_that_may_have_crashed_it_go(self):
        self.assertEqual(self.back(ROW, risk=True, crashed=True)["rows"], [])
        self.assertEqual(len(self.back(ROW, risk=False, crashed=True)["rows"]), 1, "a crash of something else")
        self.assertEqual(len(self.back(ROW, risk=True, crashed=False)["rows"]), 1, "a restart asked for meanwhile")

    def test_another_logins_or_a_broken_file_is_an_empty_list(self):
        self.assertEqual(self.back(ROW, session="before"), {"rows": [], "last": 0})
        for text in ("", "{", "null", "[]", '{"session":"now"}', '{"session":"now","rows":[null,3,{}]}'):
            self.assertEqual(self.back(text=text)["rows"], [], text)


if __name__ == "__main__":
    unittest.main()
