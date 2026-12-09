"""Deck's rule (deck_rule.py): which files are Deck's, when a computer syncs it, and its merge through `deck merge`,
here a fake `deck` on PATH that writes down how it was called.

    .github/ci/check.py --test config/hub/lib/deck_rule_test.py
"""
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="hub-deck-")
os.environ["HOME"] = HOME      # Path.home(): the rule's folder is ~/.local/share/deck

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import deck_rule  # noqa: E402

BIN = os.path.join(HOME, "bin")
CALLS = os.path.join(HOME, "calls.json")

# A fake deck: `merge` writes its arguments and the files' contents down, then answers as DECK_FAKE says
FAKE = """#!%s
import json, os, sys
args = sys.argv[1:]
files = [open(p).read() if p else None for p in args[2:]]
json.dump({"args": args, "files": files}, open(%r, "w"))
how = os.environ.get("DECK_FAKE", "ok")
if how == "usage":
    sys.exit(2)
if how == "fail":
    sys.stderr.write("deck: broken\\n")
    sys.exit(1)
sys.stdout.write("merged:" + args[1])
""" % (sys.executable, CALLS)


class DeckRuleTest(unittest.TestCase):
    def setUp(self):
        os.makedirs(BIN, exist_ok=True)
        deck = os.path.join(BIN, "deck")
        with open(deck, "w") as f:
            f.write(FAKE)
        os.chmod(deck, os.stat(deck).st_mode | stat.S_IXUSR)
        self.path = os.environ.get("PATH", "")
        os.environ["PATH"] = BIN + os.pathsep + "/usr/bin:/bin"
        os.environ.pop("DECK_FAKE", None)
        self.rule = deck_rule.DeckRule()

    def tearDown(self):
        os.environ["PATH"] = self.path

    def calls(self):
        with open(CALLS) as f:
            return json.load(f)

    def test_only_decks_data_files_are_in_it(self):
        self.assertEqual(self.rule.root(), os.path.join(HOME, ".local/share/deck"))
        for name in deck_rule.FILES:
            self.assertTrue(self.rule.accept(name), name)
            self.assertTrue(self.rule.keeps_base(name), name)
        for name in ("config.toml", "keys.toml", "playback.json", "picked.json", "sub/shelf.json", "taste.md"):
            self.assertFalse(self.rule.accept(name), name)

    def test_merge_gives_deck_the_three_sides(self):
        self.assertEqual(self.rule.merge("shelf.json", b"[1]", b"[1,2]", b"[1,3]"), b"merged:shelf.json")
        call = self.calls()
        self.assertEqual(call["args"][:2], ["merge", "shelf.json"])
        self.assertEqual(call["files"], ["[1]", "[1,2]", "[1,3]"])

    def test_without_an_agreed_version_the_base_is_an_empty_path(self):
        self.assertTrue(self.rule.merges_without_base)
        self.assertEqual(self.rule.merge("history.json", None, b"[1]", b"[2]"), b"merged:history.json")
        call = self.calls()
        self.assertEqual(call["args"][2], "")
        self.assertEqual(call["files"], [None, "[1]", "[2]"])

    def test_a_deck_that_cant_merge_leaves_both_kept(self):
        for how in ("fail", "usage"):
            os.environ["DECK_FAKE"] = how
            self.assertIsNone(self.rule.merge("shelf.json", b"[]", b"[1]", b"[2]"), how)
        os.environ["PATH"] = "/nonexistent"
        self.assertIsNone(self.rule.merge("shelf.json", b"[]", b"[1]", b"[2]"))

    def test_a_deck_built_from_source_is_found_without_it_on_path(self):
        # A systemd service's PATH has no ~/.local/bin, where Deck's own build puts it (#4685)
        local = os.path.join(HOME, ".local/bin")
        os.makedirs(local, exist_ok=True)
        shutil.copy(os.path.join(BIN, "deck"), os.path.join(local, "deck"))
        os.environ["PATH"] = "/nonexistent"
        try:
            self.assertEqual(self.rule.merge("shelf.json", b"[1]", b"[1,2]", b"[1,3]"), b"merged:shelf.json")
        finally:
            os.unlink(os.path.join(local, "deck"))

    def test_another_file_is_never_merged(self):
        self.assertIsNone(self.rule.merge("config.toml", b"", b"a", b"b"))

    def test_synced_only_once_deck_has_made_its_folder(self):
        on = Path(HOME) / "plugins-on"
        deck_rule.PLUGINS_ON = on
        folder = Path(self.rule.root())
        on.write_text("notes\ndeck\n")
        self.assertFalse(deck_rule.wanted())        # an older Deck: its data is still in ~/.config/deck
        folder.mkdir(parents=True)
        try:
            self.assertTrue(deck_rule.wanted())
            on.write_text("notes\n")
            self.assertFalse(deck_rule.wanted())    # the plugin off
            on.unlink()
            self.assertTrue(deck_rule.wanted())     # no desktop's list: the folder alone
        finally:
            folder.rmdir()


if __name__ == "__main__":
    unittest.main()
