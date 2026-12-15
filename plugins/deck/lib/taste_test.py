#!/usr/bin/env python3
"""Deck's Claude (#5215): taste.md written whole and undone, `deck taste` made small, Curated's list through a stand-in
`deck curate submit` and undone, and the chat's tools limited to Deck's. A throwaway HOME and a stand-in `deck` on PATH,
so no real Deck, Spotify or Claude is asked. Run with .github/ci/check.py --test plugins/deck/lib/taste_test.py."""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import curate  # noqa: E402
import deck_chat  # noqa: E402
import taste  # noqa: E402

PROFILE = {
    "notes": "Slowdive, Talk Talk",
    "played_in_deck": ["Broadcast – Tender Buttons"],
    "not_on_spotify": [],
    "shelf": [{"artist": "Talk Talk", "album": "Spirit of Eden", "year": 1988}],
    "history": [{"artist": f"A{i}", "album": f"B{i}", "round": "2026-W41", "rejected": i == 1, "on_shelf": i == 2}
                for i in range(taste.HISTORY_MOST + 5)],
}


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        env = mock.patch.dict(os.environ, {"HOME": str(self.home), "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"})
        env.start()
        self.addCleanup(env.stop)

    def deck(self, script):
        f = self.bin / "deck"
        f.write_text("#!/bin/sh\n" + script + "\n")
        f.chmod(0o755)


class Taste(Home):
    def test_write_and_undo(self):
        path = self.home / ".config/deck/taste.md"
        self.assertFalse(taste.read()["exists"])
        none = taste.snapshot()
        self.assertEqual(none["snapshot"], "none")
        taste.write({"text": "## Favourite artists\n- Slowdive"})
        self.assertEqual(path.read_text(), "## Favourite artists\n- Slowdive\n")
        snap = taste.snapshot()
        taste.write({"text": "## Favourite artists\n- Slowdive\n- Broadcast\n"})
        self.assertIn("Broadcast", taste.read()["text"])
        taste.restore(snap["snapshot"])
        self.assertEqual(path.read_text(), "## Favourite artists\n- Slowdive\n")
        taste.restore(none["snapshot"])     # there was none: it goes
        self.assertFalse(path.exists())

    def test_refuses_empty_too_long_and_foreign_copy(self):
        with self.assertRaises(taste.Failed):
            taste.write({"text": "  \n"})
        with self.assertRaises(taste.Failed):
            taste.write({"text": "x" * (taste.MOST + 1)})
        other = self.home / "taste-x.md"
        other.write_text("not ours")
        with self.assertRaises(taste.Failed):
            taste.restore(str(other))

    def test_profile_is_compact(self):
        self.deck(f"cat <<'EOF'\n{json.dumps(PROFILE)}\nEOF")
        p = taste.profile()
        self.assertEqual(p["shelf"], ["Talk Talk – Spirit of Eden (1988)"])
        self.assertEqual(p["older_suggestions_left_out"], 5)
        total = len(p["suggested_before"]) + len(p["suggested_rejected"]) + len(p["suggested_on_shelf"])
        self.assertEqual(total, taste.HISTORY_MOST)
        self.assertEqual(p["suggested_before"][0], f"A{taste.HISTORY_MOST + 4} – B{taste.HISTORY_MOST + 4}")  # newest first

    def test_profile_says_why_it_failed(self):
        self.deck('echo "deck: Last.fm error 33: Pro Required" >&2; exit 1')
        with self.assertRaisesRegex(taste.Failed, "update Deck"):
            taste.profile()


class Curate(Home):
    ALBUMS = {"albums": [{"artist": "Ride", "album": "Nowhere", "reason": "Like Slowdive.", "genre": "shoegaze"}]}

    def test_submit_passes_candidates_and_dry_run(self):
        seen = self.home / "seen"
        self.deck(f'echo "$*" > {seen}.args; cat > {seen}; echo \'{{"accepted": [], "missing": 20}}\'')
        self.assertEqual(curate.submit(self.ALBUMS, dry_run=True)["missing"], 20)
        self.assertEqual(Path(f"{seen}.args").read_text().strip(), "curate submit --dry-run")
        self.assertEqual(json.loads(seen.read_text())[0]["album"], "Nowhere")
        curate.submit(self.ALBUMS, dry_run=False)
        self.assertEqual(Path(f"{seen}.args").read_text().strip(), "curate submit")

    def test_refuses_bad_candidates(self):
        for bad in ({}, {"albums": []}, {"albums": [{"artist": "Ride", "album": "Nowhere", "reason": ""}]},
                    {"albums": [{"artist": "R", "album": "N", "reason": "r", "genre": 3}]},
                    {"albums": [dict(self.ALBUMS["albums"][0]) for _ in range(curate.MOST + 1)]}):
            with self.assertRaises(curate.Failed):
                curate.candidates(bad)

    def test_deck_error_is_words(self):
        self.deck('echo "deck: Spotify is rate limiting Deck" >&2; exit 1')
        with self.assertRaisesRegex(curate.Failed, "rate limiting"):
            curate.submit(self.ALBUMS, dry_run=True)

    def test_undo_brings_the_list_back(self):
        data = self.home / ".local/share/deck"
        data.mkdir(parents=True)
        (data / "curated.json").write_text('{"round": "old"}')
        snap = curate.snapshot()["snapshot"]
        (data / "curated.json").write_text('{"round": "new"}')
        (data / "curated-history.json").write_text("[1]")      # there was none before
        curate.restore(snap)
        self.assertEqual((data / "curated.json").read_text(), '{"round": "old"}')
        self.assertFalse((data / "curated-history.json").exists())
        with self.assertRaises(curate.Failed):
            curate.restore(str(self.home))


class Chat(Home):
    def test_say_has_only_decks_tools(self):
        with mock.patch.object(deck_chat.claude_chat, "why_not", return_value=""):
            argv = deck_chat.argv("say", ["--json", "--", "hi"])
        tools = argv[argv.index("--only-tools") + 1].split(",")
        self.assertTrue(all(t.startswith("deck_") for t in tools))
        self.assertIn("deck_taste_write", tools)
        self.assertNotIn("deck_control", tools)
        self.assertEqual(argv[-2:], ["--", "hi"])
        # Every tool it names is in Deck's mcp.json
        names = {t["name"] for t in json.loads((HERE.parent / "mcp.json").read_text())["tools"]}
        self.assertLessEqual(set(tools), names)

    def test_refuses_unknown_action(self):
        with self.assertRaises(deck_chat.Refused):
            deck_chat.argv("rm", [])

    def test_can(self):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            deck_chat.main(["can"])
        self.assertIn("can", json.loads(out.getvalue()))


if __name__ == "__main__":
    unittest.main()
