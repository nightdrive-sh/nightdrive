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
import claude_chat  # noqa: E402  (on the path by deck_chat)
from app_chat import ChatError  # noqa: E402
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

    def test_a_card_in_decks_own_conversation(self):
        """The list written is a card in Deck's conversation, by its created time (#5471); from any other Claude none"""
        sys.path.append(str(HERE.parent / "app" / "kit"))
        import claude_chat
        data = self.home / ".local/share/deck"
        self.deck(f"mkdir -p {data}; echo '{{\"created\": \"2026-12-18T22:00:00+02:00\", \"albums\": [{{}}, {{}}]}}' "
                  f"> {data}/curated.json; echo '{{}}'")
        with mock.patch.object(claude_chat, "added", return_value=True) as added:
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_CHAT": "deck"}):
                curate.submit(self.ALBUMS, dry_run=True)        # a check writes nothing: no card
                curate.submit(self.ALBUMS, dry_run=False)
            added.assert_called_once_with("deck", [("curated:2026-12-18T22:00:00+02:00", "Curated list · 2 albums")])
            added.reset_mock()
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_CHAT": "notes"}):
                curate.submit(self.ALBUMS, dry_run=False)
            os.environ.pop("NIGHTDRIVE_CHAT", None)
            curate.submit(self.ALBUMS, dry_run=False)
            added.assert_not_called()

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

    def test_undo_brings_the_list_back_and_keeps_not_for_me(self):
        data = self.home / ".local/share/deck"
        data.mkdir(parents=True)
        old = {"round": "2026-W49", "created": "old", "albums": []}
        (data / "curated.json").write_text(json.dumps(old))
        (data / "curated-history.json").write_text(json.dumps([{"uri": "u0", "round": "2026-W49", "rejected": False}]))
        snap = curate.snapshot()["snapshot"]
        # The write, then Not for me to one of its albums
        (data / "curated.json").write_text(json.dumps({"round": "2026-W51", "created": "new", "albums": []}))
        (data / "curated-history.json").write_text(json.dumps([
            {"uri": "u0", "round": "2026-W49", "rejected": False},
            {"uri": "u1", "round": "2026-W51", "rejected": False},
            {"uri": "u2", "round": "2026-W51", "rejected": True}]))
        curate.restore(snap, "new")
        self.assertEqual(json.loads((data / "curated.json").read_text()), old)
        self.assertEqual([h["uri"] for h in json.loads((data / "curated-history.json").read_text())], ["u0", "u2"])
        with self.assertRaises(curate.Failed):
            curate.restore(str(self.home), "new")

    def test_undo_leaves_a_newer_list(self):
        data = self.home / ".local/share/deck"
        data.mkdir(parents=True)
        snap = curate.snapshot()["snapshot"]
        newer = '{"round": "2026-W51", "created": "newer", "albums": []}'
        (data / "curated.json").write_text(newer)       # New list ran after Claude's
        with self.assertRaisesRegex(curate.Failed, "newer list"):
            curate.restore(snap, "claudes")
        self.assertEqual((data / "curated.json").read_text(), newer)

    def test_write_says_which_list(self):
        data = self.home / ".local/share/deck"
        data.mkdir(parents=True)
        self.deck(f"cat >/dev/null; echo '{{\"round\": \"W\", \"created\": \"c1\", \"albums\": []}}' > {data}/curated.json; "
                  "echo '{\"accepted\": []}'")
        self.assertEqual(curate.submit(self.ALBUMS, dry_run=False)["list_created"], "c1")


class Chat(Home):
    def test_say_has_only_decks_tools(self):
        with mock.patch.object(claude_chat, "why_not", return_value=""):
            argv = deck_chat.CHAT.argv("say", ["--json", "--", "hi"])
        tools = argv[argv.index("--only-tools") + 1].split(",")
        self.assertTrue(all(t.startswith("deck_") for t in tools))
        self.assertIn("deck_taste_write", tools)
        self.assertNotIn("deck_control", tools)
        self.assertEqual(argv[-2:], ["--", "hi"])
        # Every tool it names is in Deck's mcp.json
        names = {t["name"] for t in json.loads((HERE.parent / "mcp.json").read_text())["tools"]}
        self.assertLessEqual(set(tools), names)

    def test_refuses_unknown_action(self):
        with self.assertRaises(ChatError):
            deck_chat.CHAT.argv("rm", [])

    def test_can(self):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            deck_chat.CHAT.main(["can"])
        self.assertIn("can", json.loads(out.getvalue()))


if __name__ == "__main__":
    unittest.main()
