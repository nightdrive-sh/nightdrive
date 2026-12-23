#!/usr/bin/env python3
"""Files' search in the text of files below a folder (grep.py, #3298). It finds files at every depth whose text has
the words, case left aside and as plain text; each row has the folder it is in and its first matching line with where
the words are in it and how many lines match; hidden files only with --hidden and .git never; an .ignore file and
binary files are left out; a long line is cut around the words; a name not in UTF-8 is a row like any other;
without rg it says so."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grep, search  # noqa: E402

RG = shutil.which("rg")


def run(folder, words, hidden=False):
    lines = []
    grep.search(str(folder), words, hidden=hidden, emit=lines.append, rg=RG)
    out = [json.loads(x) for x in lines]
    rows = [r for o in out if "rows" in o for r in o["rows"]]
    return rows, out[-1]


@unittest.skipUnless(RG, "ripgrep isn't installed (dnf install ripgrep)")
class Grep(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        files = {
            "notes.md": "Meeting\nThe Budget is approved.\nbudget again\n",
            "work/2026/q3/plan.txt": "nothing here\n\tsecond: [budget] (draft)\n",
            "work/other.txt": "no match\n",
            ".hidden/secret.txt": "budget\n",
            ".git/config": "budget\n",
            "build/out.txt": "budget\n",
            "dash.txt": "a -budget- b\n",
            "ä.txt": "ääkkösiä ennen budget jälkeen\n",
        }
        for p, text in files.items():
            f = self.root / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        (self.root / "picture.bin").write_bytes(b"\x89PNG\0\0budget\0")
        (self.root / ".ignore").write_text("build/\n")

    def tearDown(self):
        self.tmp.cleanup()

    def by_name(self, rows):
        return {r["name"]: r for r in rows}

    def test_text_at_every_depth_case_left_aside(self):
        rows, last = run(self.root, "budget")
        self.assertEqual(sorted(self.by_name(rows)), ["dash.txt", "notes.md", "plan.txt", "ä.txt"])
        self.assertEqual(last, {"done": True, "count": 4, "capped": False})

    def test_a_row_has_its_first_line_and_count(self):
        r = self.by_name(run(self.root, "budget")[0])["notes.md"]
        self.assertEqual((r["line"], r["text"], r["hits"], r["more"]), (2, "The Budget is approved.", 2, False))
        self.assertEqual(r["text"][r["at"]:r["at"] + r["len"]], "Budget")
        self.assertEqual(r["folder"], "")
        p = self.by_name(run(self.root, "budget")[0])["plan.txt"]
        self.assertEqual(p["folder"], os.path.join("work", "2026", "q3"))
        self.assertEqual(p["text"], "second: [budget] (draft)")       # the tab before it left out
        self.assertEqual((p["dir"], p["size"] > 0, p["modified"] > 0), (False, True, True))

    def test_offsets_are_characters(self):
        r = self.by_name(run(self.root, "budget")[0])["ä.txt"]
        self.assertEqual(r["text"][r["at"]:r["at"] + r["len"]], "budget")

    def test_words_are_plain_text(self):
        self.assertEqual(sorted(self.by_name(run(self.root, "[budget]")[0])), ["plan.txt"])
        self.assertEqual(sorted(self.by_name(run(self.root, "-budget-")[0])), ["dash.txt"])
        self.assertEqual(run(self.root, "budg.t")[0], [])

    def test_hidden_only_when_asked_git_ignore_and_binary_never(self):
        names = self.by_name(run(self.root, "budget", hidden=True)[0])
        self.assertIn("secret.txt", names)
        for left_out in ("config", "out.txt", "picture.bin"):
            self.assertNotIn(left_out, names)

    def test_a_long_line_is_cut_around_the_words(self):
        (self.root / "long.txt").write_text("x" * 500 + " budget " + "y" * 500 + "\n" + "budget\n" * 150)
        r = self.by_name(run(self.root, "budget")[0])["long.txt"]
        self.assertTrue(r["text"].startswith("…"))
        self.assertEqual(r["text"][r["at"]:r["at"] + r["len"]], "budget")
        self.assertLessEqual(r["at"], grep.BEFORE + 1)
        self.assertLessEqual(len(r["text"]), grep.LONGEST)
        self.assertEqual((r["hits"], r["more"]), (grep.PER_FILE, True))

    def test_batches(self):
        for i in range(search.BATCH + 5):
            (self.root / f"many-{i}").write_text("needle\n")
        lines = []
        grep.search(str(self.root), "needle", emit=lines.append, rg=RG)
        batches = [json.loads(x)["rows"] for x in lines[:-1]]
        self.assertEqual([len(b) for b in batches], [search.BATCH, 5])
        self.assertEqual(json.loads(lines[-1])["count"], search.BATCH + 5)


@unittest.skipUnless(RG, "ripgrep isn't installed (dnf install ripgrep)")
class NotUtf8(unittest.TestCase):
    def test_a_name_not_in_utf8_is_found_and_the_rest_too(self):
        """rg gives such a path in base64: it was made a name that isn't there (skipped), and print stopped at the
        name all the same (#4721)"""
        with tempfile.TemporaryDirectory() as tmp:
            root = os.fsencode(os.path.realpath(tmp))
            for name in (b"k\xe4yr\xe4.txt", b"z.txt"):
                with open(os.path.join(root, name), "w") as f:
                    f.write("a budget line\n")
            r = subprocess.run([sys.executable, "-I", str(HERE / "grep.py"), os.fsdecode(root), "budget"],
                               capture_output=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr.decode())
            out = [json.loads(x) for x in r.stdout.decode("ascii").splitlines()]
            rows = [row for o in out if "rows" in o for row in o["rows"]]
            self.assertEqual(sorted(os.fsencode(row["name"]) for row in rows), [b"k\xe4yr\xe4.txt", b"z.txt"])
            self.assertTrue(all(os.path.exists(row["path"]) and row["text"] == "a budget line" for row in rows))


class Excerpt(unittest.TestCase):
    def test_short_line_whole(self):
        self.assertEqual(grep.excerpt("  find me\n", 2, 6), ("find me", 0, 4))


class Missing(unittest.TestCase):
    def test_without_rg(self):
        old = os.environ.get("PATH")
        os.environ["PATH"] = ""
        try:
            lines = []
            self.assertIsNone(grep.search("/", "x", emit=lines.append))
            self.assertEqual([json.loads(x) for x in lines], [{"missing": "rg"}])
        finally:
            os.environ["PATH"] = old


if __name__ == "__main__":
    unittest.main()
