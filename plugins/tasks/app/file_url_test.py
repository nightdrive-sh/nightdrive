#!/usr/bin/env python3
"""The window's JavaScript of #4769, under Node: the kit's FilePath.js puts a path in a file: URL a part
at a time and FileUrl.js reads a dropped one back (report#2.pdf opened /tmp/report), and Status.threadLive says when a page reads its conversation
every 3 s. `.github/ci/check.py --test plugins/tasks/app/file_url_test.py`."""

import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import windowjs  # noqa: E402


def library(name, *functions):
    """A library file as QML imports it, `name.f`, for Node, with whatever it imports itself (windowjs, #6207)"""
    return f"const {os.path.basename(name)} = (() => {{\n{windowjs.script(name + '.js')}\nreturn {{ {', '.join(functions)} }}\n}})()\n"


JS = library("kit/FilePath", "url") + library("FileUrl", "toPath", "paths") + library("Status", "threadLive", "turnMark")


@unittest.skipUnless(shutil.which("node"), "needs node, to run the window's JavaScript")
class WindowJs(unittest.TestCase):
    def js(self, expr):
        p = subprocess.run(["node", "-e", JS + f"\nprocess.stdout.write(JSON.stringify({expr}));\n"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_a_path_with_url_characters_goes_there_and_back(self):
        for path in ["/tmp/report#2.pdf", "/tmp/a?b.txt", "/tmp/100%25 sure.png", "/home/x/Kuvat/äö å.png"]:
            url = self.js(f"FilePath.url({json.dumps(path)})")
            self.assertTrue(url.startswith("file:///"), url)
            self.assertNotIn("#", url)
            self.assertNotIn("?", url)
            self.assertEqual(self.js(f"FileUrl.toPath({json.dumps(url)})"), path)
        self.assertEqual(self.js('FilePath.url("/tmp/report#2.pdf")'), "file:///tmp/report%232.pdf")

    def test_only_local_files_are_paths(self):
        urls = ["file:///tmp/a%20b.txt", "https://example.com/x.pdf", "file://localhost/tmp/c", "file://host/d",
                "file:///tmp/bad%zz"]
        self.assertEqual(self.js(f"FileUrl.paths({json.dumps(urls)})"), ["/tmp/a b.txt", "/tmp/c"])
        self.assertEqual(self.js('FileUrl.paths(["https://example.com"])'), [])
        self.assertEqual(self.js("FileUrl.paths(undefined)"), [])

    def test_the_thread_is_read_while_the_session_works_or_asks(self):
        for kind in ("working", "asking", "permission"):
            self.assertTrue(self.js(f'Status.threadLive({{ kind: "{kind}" }})'), kind)
        self.assertTrue(self.js('Status.threadLive({ kind: "", running: true })'))
        for kind in ("replied", "done", "closed", "failed", "stopped", ""):
            self.assertFalse(self.js(f'Status.threadLive({{ kind: "{kind}", running: false }})'), kind)
        self.assertFalse(self.js("Status.threadLive(undefined)"))
        # A terminal's turn that no read saw working: its new last line or end still reads the thread
        a = self.js('Status.turnMark({ kind: "replied", last: "one", ended: 5 })')
        self.assertNotEqual(a, self.js('Status.turnMark({ kind: "replied", last: "two", ended: 5 })'))
        self.assertNotEqual(a, self.js('Status.turnMark({ kind: "replied", last: "one", ended: 9 })'))


if __name__ == "__main__":
    unittest.main()
