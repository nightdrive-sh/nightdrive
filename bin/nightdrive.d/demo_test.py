#!/usr/bin/env python3
"""nightdrive demo (#5502): the list has every demo with its title and not the kit, --print gives a demo's file address
and a wrong name (or a path out of docs/demos) fails; and every demo loads the desk's kit by the relative path that
opens it from file://. Nothing is opened: xdg-open is a stub that fails the test if it runs.
Run through .github/ci/check.py --test bin/nightdrive.d/demo_test.py."""
import os, re, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ND = os.path.join(REPO, "bin/nightdrive")
DEMOS = os.path.join(REPO, "docs/demos")


class Demo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        stub = os.path.join(tmp.name, "xdg-open")
        with open(stub, "w") as f: f.write("#!/bin/sh\necho opened >&2; exit 9\n")
        os.chmod(stub, 0o755)
        self.env = {**os.environ, "HOME": tmp.name, "PATH": tmp.name + ":" + os.environ.get("PATH", "")}

    def nd(self, *args):
        return subprocess.run([ND, "demo", *args], env=self.env, capture_output=True, text=True, timeout=20)

    def test_the_list_has_each_demo_and_its_title(self):
        r = self.nd()
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = dict(line.split("\t", 1) for line in r.stdout.splitlines())
        self.assertIn("ask-claude", rows)
        self.assertIn("#5478", rows["ask-claude"])
        self.assertIn("template", rows)
        self.assertNotIn("kit", rows)

    def test_print_gives_the_file(self):
        r = self.nd("ask-claude", "--print")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "file://" + os.path.join(DEMOS, "ask-claude/index.html"))

    def test_a_wrong_name_fails_and_opens_nothing(self):
        for name in ("nope", "kit", "../ask-claude", "ask-claude/../template"):
            r = self.nd(name)
            self.assertEqual(r.returncode, 1, name)
            self.assertIn("no demo called", r.stderr)
            self.assertNotIn("opened", r.stderr)

    def test_every_demo_loads_the_kit(self):
        for name in os.listdir(DEMOS):
            page = os.path.join(DEMOS, name, "index.html")
            if name == "kit" or not os.path.isfile(page):
                continue
            with open(page) as f: html = f.read()
            self.assertIn('<link rel="stylesheet" href="../kit/desk.css">', html, name)
            # A classic script first in <body>, so Desk is there for the demo's own and file:// needs no server
            self.assertRegex(html, r'<body[^>]*>\s*<script src="\.\./kit/desk\.js"></script>', name)
            self.assertTrue(re.search(r"<title>.*#\d+|<title>Template", html), f"{name}: its task number in <title>")


if __name__ == "__main__":
    unittest.main()
