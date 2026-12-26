#!/usr/bin/env python3
"""Notes' folders Claude uses without asking (#6069): `.github/ci/check.py --test config/mcp/free_folders_test.py`. The
registry with the real `notes` command, in a home of its own with made-up notes; the card is a stand-in that refuses and
counts, so a call that ran with no card in between was let through.
- Inside the folder everything runs on Ask and on No; outside, the area's rights decide as before.
- The ways past it: .., links, another case, a title two notes have, a move in or out, an undo, a folder renamed or made anew.
- What a list or a search narrowed to the folder tells: nothing of the outside.
- Only the user gives it: no card, grant, level or file without the folder's own mark does."""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import access  # noqa: E402
import allowed  # noqa: E402
import bound  # noqa: E402
import changes  # noqa: E402
import confirm  # noqa: E402
import grants  # noqa: E402
import registry  # noqa: E402
import undo  # noqa: E402
from run import ToolError  # noqa: E402

CARD = "Your card: 4242 4242 4242 4242, PIN 4829"


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.notes = self.home / "Notes"
        for d in ("Shared/Topics", "Private", "Work"):
            (self.notes / d).mkdir(parents=True)
        self.put("Shared/Kernel.md", "# Kernel\n\nThe version is 7.2. #kernel\nIt boots.\n")
        self.put("Shared/Topics/Fonts.md", "# Fonts\n\nInter, the version is 4.\n")
        self.put("Private/Diary.md", "# Diary\n\nA secret version. #hush\n")
        self.put("Top.md", "# Top\n\nversion\n")
        self.file = self.home / "claude-access.json"
        (self.home / "active").write_text("notes\t/nowhere\n")
        keep = {k: v for k, v in os.environ.items()
                if not k.startswith(("XDG_", "NIGHTDRIVE_", "NOTES_", "CLAUDE"))}
        env = {**keep, "HOME": str(self.home), "NOTES_DIR": str(self.notes)}
        self.cards, self.answer = [], False
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(access, "FILE", self.file),
                  mock.patch.object(access, "INSTALL_STATE", self.home / "mcp-install.json"),
                  mock.patch.object(allowed, "FILE", self.home / "allowed.json"),
                  mock.patch.object(grants, "STATE", self.home / "grants.json"),
                  mock.patch.object(changes, "FILE", self.home / "changes.jsonl"),
                  mock.patch.object(undo, "show", lambda *a: None),
                  mock.patch.object(confirm, "ask", self.card)):
            p.start()
            self.addCleanup(p.stop)
        self.reg = registry.Registry(active=self.home / "active", access_file=self.file, log=lambda t: None)
        # undo.py makes a registry of its own: this one's plugins
        made = mock.patch.object(registry, "Registry", lambda: self.reg)
        made.start()
        self.addCleanup(made.stop)
        self.level("ask")
        self.allow("Shared")

    def put(self, nid, text):
        (self.notes / nid).write_text(text)

    def level(self, *values):
        """Notes' Read, Modify and Delete; one value for all"""
        for right, value in zip(access.RIGHTS, values * 3 if len(values) == 1 else values):
            access.set_value("notes", right, value, self.file)

    def allow(self, folder, how="add"):
        access.set_option("notes", "folders", how, folder, path=self.file)

    def card(self, tool, arguments, timeout=None):
        self.cards.append((tool.name, tool.spec.get("card_note")))
        return self.answer

    def call(self, name, **arguments):
        """The tool's answer as its JSON"""
        answer = self.reg.call(name, arguments)
        return answer.get("structuredContent") or json.loads(answer["content"][0]["text"])

    def free(self, name, **arguments):
        before = len(self.cards)
        out = self.call(name, **arguments)
        self.assertEqual(len(self.cards), before, f"{name} asked")
        return out

    def asks(self, name, **arguments):
        self.reg.pace.refusals.clear()      # the same call refused a moment ago would show no card
        before = len(self.cards)
        with self.assertRaises(ToolError) as caught:
            self.call(name, **arguments)
        self.assertEqual(len(self.cards), before + 1, f"{name} didn't ask: {caught.exception}")

    def refused(self, name, words, **arguments):
        before = len(self.cards)
        with self.assertRaises(ToolError) as caught:
            self.call(name, **arguments)
        self.assertEqual(len(self.cards), before, f"{name} asked")
        self.assertIn(words, str(caught.exception))


class Inside(Case):
    def everything(self):
        note = self.free("notes_read", note="Shared/Kernel.md")
        done = self.free("notes_correct", note=note["id"], rev=note["rev"], edits=[{"old": "7.2", "new": "7.3"}])
        self.assertIn("The version is 7.3. #kernel\nIt boots.", (self.notes / "Shared/Kernel.md").read_text())
        self.free("notes_correct", note="Kernel", rev=done["rev"], edits=[{"old": "It boots.\n", "new": ""}])
        self.free("notes_append", note="Kernel", text="More.")
        made = self.free("notes_create", title="New", text="x", folder="Shared/Later")["id"]
        self.assertEqual(made, "Shared/Later/New.md")
        named = self.free("notes_rename", note=made, title="Newer")["id"]
        moved = self.free("notes_move", note=named, folder="Shared/Topics")["id"]
        self.free("notes_trash", note=moved)
        self.assertFalse((self.notes / moved).exists())
        self.assertEqual([c["id"] for c in self.free("notes_search", query="version", folder="Shared")["notes"]],
                         [self.free("notes_list", folder="Shared")["notes"][0]["id"], "Shared/Topics/Fonts.md"])

    def test_no_card_on_ask(self):
        self.everything()

    def test_nor_on_no(self):
        self.level("no")
        self.everything()

    def test_every_change_has_its_undo(self):
        """Claude's undo_change of a change there asks no more than the change did, on No too."""
        for value in ("ask", "no"):
            self.level(value)
            was = {p: p.read_text() for p in sorted(self.notes.rglob("*.md"))}
            note = self.free("notes_read", note="Kernel")
            self.free("notes_correct", note="Kernel", rev=note["rev"], edits=[{"old": "7.2", "new": "8"}])
            self.free("notes_append", note="Fonts", text="More.")
            self.free("notes_create", title="New", text="x", folder="Shared")
            self.free("notes_rename", note="Fonts", title="Type")
            self.free("notes_move", note="Kernel", folder="Shared/Topics")
            self.free("notes_trash", note="Type")
            log = [e["id"] for e in changes.read() if e["state"] == "done"]
            self.assertEqual(len(log), 6)
            for i in reversed(log):
                undo.undo_change({"id": i})
            self.assertEqual(self.cards, [])
            self.assertEqual({p: p.read_text() for p in sorted(self.notes.rglob("*.md"))}, was)

    def test_told_to_claude_and_the_page(self):
        listed = {t["name"]: t["description"] for t in self.reg.list()}
        self.assertIn("without asking the user: Shared.", listed["notes_read"])
        self.level("no")
        self.assertIn("Those of Notes are listed, but for these folders alone: Shared.", self.reg.off_line())
        tools = list(self.reg.load()[0].values())
        row = next(a for a in access.load(self.file).summary(tools)["areas"] if a["id"] == "notes")
        self.assertEqual([row["rights"][r]["free"] for r in access.RIGHTS], [["Shared"]] * 3)
        self.level("allow")
        self.assertNotIn("without asking the user", {t["name"]: t["description"] for t in self.reg.list()}["notes_read"])

    def test_a_once_grant_is_not_spent_there(self):
        self.level("no")
        self.reg.grants.add("notes", "read", "once")
        self.free("notes_read", note="Kernel")
        self.free("notes_read", note="Diary")
        self.refused("notes_read", "outside Shared", note="Diary")


class Outside(Case):
    def test_asks_as_before(self):
        for name, args in (("notes_read", {"note": "Private/Diary.md"}), ("notes_read", {"note": "Diary"}),
                           ("notes_read", {"note": "Not there"}), ("notes_append", {"note": "Top", "text": "x"}),
                           ("notes_correct", {"note": "Top", "rev": "x", "edits": [{"old": "a", "new": "b"}]}),
                           ("notes_create", {"title": "X", "text": "", "folder": "Work"}),
                           ("notes_create", {"title": "X", "text": ""}), ("notes_rename", {"note": "Top", "title": "T"}),
                           ("notes_trash", {"note": "Top"}), ("notes_search", {"query": "version"}),
                           ("notes_search", {"query": "version", "folder": "Private"}), ("notes_list", {}),
                           ("notes_list", {"folder": ""}), ("notes_list", {"tag": "kernel"})):
            with self.subTest(name=name, args=args):
                self.asks(name, **args)

    def test_no_refuses_and_says_where(self):
        self.level("no")
        self.refused("notes_read", "outside Shared", note="Diary")
        self.refused("notes_list", "access_request")
        self.allow("Shared", "remove")
        self.assertNotIn("notes_read", {t["name"] for t in self.reg.list()})
        with self.assertRaises(registry.UnknownTool):
            self.reg.call("notes_read", {"note": "Kernel"})

    def test_allow_runs_as_before(self):
        self.level("allow")
        self.assertEqual(self.free("notes_list")["total"], 4)
        self.free("notes_move", note="Diary", folder="Shared")

    def test_other_paths(self):
        """.., links both ways, a link for the folder, another case, a hidden part"""
        (self.notes / "Shared/out.md").symlink_to(self.notes / "Private/Diary.md")
        (self.notes / "Private/in.md").symlink_to(self.notes / "Shared/Kernel.md")
        (self.notes / "Shared/Sub").symlink_to(self.notes / "Private")
        (self.notes / "shared").mkdir()
        self.put("shared/Other.md", "# Other\n")
        for nid in ("Shared/../Private/Diary.md", "Shared/out.md", "Private/in.md", "Shared/Sub/Diary.md",
                    "shared/Other.md", "SHARED/Kernel.md", "/../Private/Diary.md", str(self.notes / "Private/Diary.md")):
            with self.subTest(nid=nid):
                self.asks("notes_read", note=nid)
                self.asks("notes_trash", note=nid)
        for folder in ("Shared/../Private", "Shared/Sub", "shared", "SHARED", "Shared/Sub/New", "..", "/"):
            with self.subTest(folder=folder):
                self.asks("notes_list", folder=folder)
                self.asks("notes_create", title="X", text="", folder=folder)

    def test_a_title_two_notes_have(self):
        self.put("Private/K.md", "# kernel\n\nOutside.\n")
        os.utime(self.notes / "Private/K.md", (1, 1))      # the older one: find alone would give the one inside
        self.asks("notes_read", note="Kernel")
        self.free("notes_read", note="Shared/Kernel.md")

    def test_the_command_keeps_to_it_too(self):
        """A call weighed as inside, the note swapped for a link before it runs: the command itself refuses."""
        weigh = registry.free_folders.weigh

        def swapped(*args, **kw):
            said = weigh(*args, **kw)
            (self.notes / "Shared/Kernel.md").unlink()
            (self.notes / "Shared/Kernel.md").symlink_to(self.notes / "Private/Diary.md")
            return said
        with mock.patch.object(registry.free_folders, "weigh", swapped):
            self.refused("notes_read", "without asking", note="Shared/Kernel.md")


class Told(Case):
    def test_nothing_of_the_outside(self):
        for value in ("ask", "no"):
            self.level(value)
            for out in (self.free("notes_list", folder="Shared"), self.free("notes_search", query="version", folder="Shared"),
                        self.free("notes_list", folder="Shared", tag="kernel")):
                text = json.dumps(out)
                for word in ("Private", "Diary", "hush", "Work", "Top.md", "secret"):
                    self.assertNotIn(word, text)
            out = self.free("notes_list", folder="Shared")
            self.assertEqual((out["count"], out["total"]), (2, 2))
            self.assertEqual([(f["path"], f["count"]) for f in out["folders"]], [("Shared", 2), ("Shared/Topics", 1)])
            self.assertEqual([t["name"] for t in out["tags"]], ["kernel"])

    def test_a_picture_an_outside_note_shows_stays(self):
        (self.notes / "Shared/cat.png").write_bytes(b"png")
        self.put("Shared/Cat.md", "# Cat\n\n![](cat.png)\n")
        self.put("Top.md", "# Top\n\n![](Shared/cat.png)\n")
        self.free("notes_trash", note="Shared/Cat.md")
        self.assertTrue((self.notes / "Shared/cat.png").exists())


class Moves(Case):
    def test_out_is_the_outsides(self):
        self.asks("notes_move", note="Kernel", folder="Work")
        self.level("ask", "allow", "ask")
        self.free("notes_move", note="Kernel", folder="Work")

    def test_in_takes_the_strictest(self):
        """Modify at Allow, as on Normal: a move in would let Claude read the note, which Read asks about."""
        self.level("ask", "allow", "ask")
        self.asks("notes_move", note="Diary", folder="Shared")
        self.assertIn("without asking: Shared", self.cards[-1][1])
        self.asks("notes_move", note="Diary", folder="Shared/Newly/made")
        self.level("no", "allow", "ask")
        self.refused("notes_move", "without asking: Shared", note="Diary", folder="Shared")
        self.assertTrue((self.notes / "Private/Diary.md").exists())

    def test_an_undo_that_puts_it_in(self):
        self.level("ask", "allow", "ask")
        self.free("notes_move", note="Kernel", folder="Work")
        self.put("Work/Kernel.md", "# Kernel\n\nWhat the user wrote after.\n")
        with self.assertRaises(ToolError):
            undo.undo_change({"id": changes.read()[-1]["id"]})
        self.assertEqual(len(self.cards), 1)


class TheFolder(Case):
    def test_renamed_and_another_in_its_place(self):
        os.rename(self.notes / "Shared", self.notes / "Old")
        self.asks("notes_read", note="Old/Kernel.md")
        os.rename(self.notes / "Private", self.notes / "Shared")
        self.asks("notes_read", note="Shared/Diary.md")
        rules = access.load(self.file)
        self.assertEqual((rules.option("notes", "folders"), rules.free("notes")), (["Shared"], []))
        # Back under its name it is the same folder again
        os.rename(self.notes / "Shared", self.notes / "Private")
        os.rename(self.notes / "Old", self.notes / "Shared")
        self.free("notes_read", note="Kernel")

    def test_removed_and_made_anew(self):
        shutil.rmtree(self.notes / "Shared")
        self.asks("notes_create", title="X", text="", folder="Shared")
        (self.notes / "Shared").mkdir()
        self.asks("notes_create", title="X", text="", folder="Shared")
        self.allow("Shared")            # ticked again: the one there now
        self.free("notes_create", title="X", text="", folder="Shared")

    def test_a_link_in_its_place(self):
        os.rename(self.notes / "Shared", self.notes / "Old")
        (self.notes / "Shared").symlink_to(self.notes / "Old")
        self.asks("notes_read", note="Shared/Kernel.md")

    def test_only_a_folder_there(self):
        (self.notes / "Link").symlink_to(self.notes / "Private")
        for bad in ("Nowhere", "Link", "shared", "", "..", "Shared/..", "/Shared", ".git", "Top.md"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.allow(bad)
        (self.notes / "shared").mkdir()
        self.allow("shared")            # case tells folders apart: the other stays
        self.assertEqual(access.load(self.file).free("notes"), ["Shared", "shared"])
        self.allow("shared", "remove")
        self.assertEqual(access.load(self.file).free("notes"), ["Shared"])

    def test_notes_behind_a_link(self):
        """~/Notes itself a link to a synced folder: its folders are what they are."""
        os.rename(self.notes, self.home / "Sync")
        self.notes.symlink_to(self.home / "Sync")
        self.free("notes_read", note="Kernel")
        self.free("notes_trash", note="Kernel")
        undo.undo_change({"id": changes.read()[-1]["id"]})
        self.asks("notes_read", note="Diary")


class OnlyTheUser(Case):
    def test_not_by_claudes_card(self):
        self.allow("Shared", "remove")
        self.level("no")
        self.answer = "always"
        self.reg.call("access_request", {"area": "notes", "right": "read", "why": "to read"})
        self.assertEqual(access.load(self.file).option("notes", "folders"), [])

    def test_not_by_a_name_in_the_file(self):
        """A file written elsewhere (another computer's, a program's) names a folder, but not which one it is here."""
        data = json.loads(self.file.read_text())
        self.assertRegex(data.pop("bound")["notes"]["folders"]["Shared"], r"^\d+:\d")
        for wrong in ({}, {"bound": {"notes": {"folders": {"Shared": "1:2"}}}}, {"bound": ["Shared"]},
                      {"bound": {"notes": {"folders": {"Shared": True}}}}):
            self.file.write_text(json.dumps({**data, **wrong}))
            self.asks("notes_read", note="Kernel")

    def test_a_level_takes_it_away(self):
        for level in ("strict", "normal", "open"):
            self.allow("Shared")
            access.set_level(level, self.file)
            self.assertEqual(access.load(self.file).option("notes", "folders"), [])
            self.assertNotIn("bound", json.loads(self.file.read_text()))

    def test_it_is_not_among_the_synced_settings(self):
        sys.path.insert(0, str(HERE.parent / "hypr/scripts"))
        import ndsettings_legacy
        self.assertNotIn("claude-access", Path(ndsettings_legacy.__file__).read_text())

    def test_named_as_what_claude_code_must_not_run(self):
        import claude_rules
        self.assertTrue(claude_rules.runs_kept("Bash(nightdrive mcp access option *)", claude_rules.ACCESS_COMMANDS))

    def test_other_areas_keep_their_rights(self):
        tool = SimpleNamespace(cls="act", area="notes", right="modify", spec={"within": ["x"]})
        self.assertEqual(registry.free_folders.weigh(tool, access.load(self.file), "modify", ["x"], None)[0], "ask")
        self.assertEqual(access.load(self.file).free("mail"), [])


class Masked(Case):
    def test_hidden_places(self):
        self.put("Shared/Kernel.md", f"# Bank\n\n{CARD}\nThe branch is in Turku.\n")
        note = self.free("notes_read", note="Shared/Kernel.md")
        self.assertNotIn("4829", note["text"])
        hidden = note["text"].split("\n")[2]
        fix = {"note": "Shared/Kernel.md", "rev": note["rev"]}
        self.refused("notes_correct", "Nothing was changed", edits=[{"old": "Turku", "new": f"Oulu. {hidden}"}], **fix)
        # A guess at what is hidden is answered as any text that isn't there
        self.refused("notes_correct", "0 times", edits=[{"old": "4829", "new": "1"}], **fix)
        self.refused("notes_correct", "0 times", edits=[{"old": "4828", "new": "1"}], **fix)
        self.free("notes_correct", edits=[{"old": "Turku", "new": "Oulu"}], **fix)
        self.assertEqual((self.notes / "Shared/Kernel.md").read_text(), f"# Bank\n\n{CARD}\nThe branch is in Oulu.\n")

    def test_a_title(self):
        self.put("Shared/Pin.md", "# PIN 4829\n\nx\n")
        self.refused("notes_rename", "hides from you", note="Shared/Pin.md", title="Bank PIN [code hidden]")
        self.assertIn("4829", (self.notes / "Shared/Pin.md").read_text())


    def test_answers_and_guesses(self):
        """The review's: no change's answer gives the code, nor does a search or a title tell it"""
        self.put("Shared/Gate.md", "# Gate PIN\n\n4821\n")
        answers = [self.free("notes_append", note="Shared/Gate.md", text="x"),
                   self.free("notes_move", note="Shared/Gate.md", folder="Shared/Topics"),
                   self.free("notes_rename", note="Shared/Topics/Gate.md", title="My Gate PIN"),
                   self.free("notes_search", query="gate", folder="Shared"), self.free("notes_list", folder="Shared")]
        self.assertNotIn("4821", json.dumps(answers))
        self.assertNotIn("md5", json.dumps(answers))
        found = [self.free("notes_search", query=q, folder="Shared")["count"] for q in ("4821", "4822")]
        self.assertEqual(found, [0, 0])
        self.refused("notes_rename", "hidden from you", note=answers[2]["id"], title="Gate")


class Reach(Case):
    def test_a_moved_notes_links_tell_nothing(self):
        self.put("Private/Divorce.md", "x\n")
        self.put("Shared/Links.md", "# Links\n\n![a](../Private/Divorce.md) ![b](../Private/Nope.md)\n")
        self.free("notes_move", note="Shared/Links.md", folder="Shared/Topics")
        self.assertIn("![a](../../Private/Divorce.md) ![b](../../Private/Nope.md)",
                      (self.notes / "Shared/Topics/Links.md").read_text())

    def test_with_reads_allowed_a_folder_tells_of_the_rest(self):
        self.put("Private/Diary.md", "x\n")
        self.level("allow", "ask", "ask")
        both = [json.dumps(self.free("notes_list", **k)["folders"]) for k in ({}, {"folder": "Shared"})]
        self.assertEqual(*both)
        self.assertIn("Private", both[0])


class Bound(unittest.TestCase):
    def test_identity_is_the_same_again(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"NOTES_DIR": d, "LC_ALL": "fi_FI.UTF-8"}):
            Path(d, "A/B").mkdir(parents=True)
            got = bound.identity("notes", "A/B")
            self.assertRegex(got, r"^\d+:\d+\.\d+$")
            Path(d, "A/B/x.md").write_text("x")
            self.assertEqual(bound.identity("notes", "A/B"), got)
            self.assertNotEqual(bound.identity("notes", "A"), got)
            self.assertIsNone(bound.identity("notes", "A/C"))


if __name__ == "__main__":
    unittest.main()
