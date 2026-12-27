#!/usr/bin/env python3
"""A note whose name tells a code, as Claude's tools give it (#6076): `.github/ci/check.py --test
config/mcp/coded_names_test.py`. The registry with the real `notes` command, in a home of its own with made-up notes.
- With Notes' codes hidden, no answer or error has the code, whatever is done to the note, and each tool takes the id it got.
- No guess is told right: a name, a title or a new note with the code in it is answered as one with another code.
- With codes given, Notes' own Claude (notes_open, notes_edit) sees and changes them; other notes' ids are their paths always.
"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import free_folders_test as base  # noqa: E402

import access  # noqa: E402
import changes  # noqa: E402
import confirm  # noqa: E402
import registry  # noqa: E402
import undo  # noqa: E402
from run import ToolError  # noqa: E402

GATE = "# Gate PIN 4821\n\nBy the garage. ![x](gate.png)\nCall the janitor.\n"
ALIAS = r"^(Work/)?hidden-[a-p]{12}\.md$"


class Case(base.Case):
    def setUp(self):
        super().setUp()
        self.level("allow")
        self.put("Work/Gate PIN 4821.md", GATE)
        (self.notes / "Work/gate.png").write_bytes(b"a picture")
        self.said = []

    def call(self, name, **arguments):
        try:
            answer = self.reg.call(name, arguments)
        except ToolError as e:
            self.said.append(str(e))
            raise
        self.said.append(json.dumps(answer, ensure_ascii=False))
        return answer.get("structuredContent") or json.loads(answer["content"][0]["text"])

    def error(self, name, **arguments):
        with self.assertRaises(ToolError) as e:
            self.call(name, **arguments)
        return str(e.exception)

    def codes(self, on):
        access.set_option("notes", "secrets", "on" if on else "off", path=self.file)

    def gate(self):
        return next(n for n in self.call("notes_list", limit=0)["notes"] if n["title"].startswith("Gate"))

    def own(self):
        """What only Notes' own conversation has: its two tools"""
        env = mock.patch.dict(os.environ, {registry.ONLY: "notes_open,notes_edit"})
        env.start()
        self.addCleanup(env.stop)

    def on_show(self, nid, selection=None):
        path = self.home / ".local/state/nightdrive/notes/claude/showing.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"note": nid, "recent": [nid], "selection": selection}))


class Hidden(Case):
    def tearDown(self):
        for text in self.said:
            self.assertNotIn("4821", text)

    def test_every_tool_takes_its_id(self):
        row = self.gate()
        nid = row["id"]
        self.assertRegex(nid, ALIAS)
        self.assertEqual((row["title"], row["folder"]), ("Gate PIN [code hidden]", "Work"))
        self.assertEqual([n["id"] for n in self.call("notes_search", query="garage")["notes"]], [nid])
        note = self.call("notes_read", note=nid)
        self.assertEqual(note["id"], nid)
        self.assertNotIn("path", note)
        self.assertEqual(self.call("notes_read", note="Gate PIN [code hidden]")["id"], nid)
        done = self.call("notes_correct", note=nid, rev=note["rev"], edits=[{"old": "garage", "new": "shed"}])
        self.assertEqual(done["id"], nid)
        self.assertEqual(self.call("notes_append", note=nid, text="More.")["id"], nid)
        moved = self.call("notes_move", note=nid, folder="")
        self.assertEqual(moved["id"], nid.removeprefix("Work/"))           # the same, in its new folder
        text = (self.notes / "Gate PIN 4821.md").read_text()
        self.assertEqual(text, GATE.replace("garage", "shed") + "More.\n")
        self.assertTrue((self.notes / "gate.png").is_file())
        self.assertEqual(self.call("notes_read", note=nid)["id"], moved["id"])      # by the older one too
        self.call("notes_trash", note=moved["id"])
        self.assertFalse((self.notes / "Gate PIN 4821.md").exists())
        self.error("notes_read", note=nid)

    def test_each_change_is_undone(self):
        nid = self.gate()["id"]
        path = self.notes / "Work/Gate PIN 4821.md"
        for name, more in (("notes_append", {"text": "More."}), ("notes_move", {"folder": "Private"}), ("notes_trash", {}),
                           ("notes_correct", {"rev": self.call("notes_read", note=nid)["rev"], "edits": [{"old": "garage", "new": "shed"}]})):
            self.call(name, note=nid, **more)
            self.assertFalse(path.is_file() and path.read_text() == GATE, name)
            self.said.append(json.dumps(undo.recent_changes({})))
            undo.perform(changes.read()[-1]["id"], "undo")
            self.assertEqual(path.read_text(), GATE, name)
            self.assertEqual(self.gate()["id"], nid, name)

    def test_a_change_made_with_codes_given_is_undone_once_they_are_hidden(self):
        self.codes(True)
        made = self.call("notes_create", title="Door code 7391", text="x")
        self.assertEqual(made["id"], "Door code 7391.md")
        self.codes(False)
        entry = changes.read()[-1]["id"]
        undo.perform(entry, "undo")
        self.assertFalse((self.notes / "Door code 7391.md").exists())
        self.codes(True)
        self.call("notes_append", note="Gate PIN 4821", text="More.")
        entry = changes.read()[-1]["id"]
        self.codes(False)
        for action in ("undo", "redo"):
            undo.perform(entry, action)
        self.assertEqual((self.notes / "Work/Gate PIN 4821.md").read_text(), GATE + "More.\n")
        self.said = [s for s in self.said if "hidden" in s]     # what it had with codes given

    def test_no_guess_is_told_right(self):
        def both(name, **arguments):
            """The answers to the right code and to another, that one written as the first"""
            first, other = (self.error(name, **{k: v.replace("NNNN", n) if isinstance(v, str) else v for k, v in arguments.items()})
                            for n in ("4821", "4822"))
            self.assertEqual(first, other)
        for note in ("Work/Gate PIN NNNN.md", "Work/Gate PIN NNNN", "Gate PIN NNNN", "Work//Gate PIN NNNN.md", "./Work/Gate PIN NNNN.md"):
            both("notes_read", note=note)
            both("notes_append", note=note, text="x")
            both("notes_move", note=note, folder="")
            both("notes_trash", note=note)
            both("notes_correct", note=note, rev="x", edits=[{"old": "a", "new": "b"}])
        self.assertTrue((self.notes / "Work/Gate PIN 4821.md").is_file())

    def test_a_new_note_with_the_guess_tells_nothing(self):
        nid = self.gate()["id"]
        for title in ("Gate PIN 4821", "Gate PIN 4822", "Gate PIN 4821 2"):     # taken, free, and taken by the first
            self.assertRegex(self.call("notes_create", title=title, text="x", folder="Work")["id"], ALIAS)
        # Nor where the note was before it was moved or trashed: not the same id again
        self.call("notes_move", note=nid, folder="Private")
        for folder in ("Work", "Private"):
            self.assertNotEqual(self.call("notes_create", title="Gate PIN 4821", text="x", folder=folder)["id"].rpartition("/")[2],
                                nid.rpartition("/")[2])
        again = self.call("notes_read", note=nid)
        self.assertIn("garage", again["text"])
        self.call("notes_trash", note=nid)
        made = self.call("notes_create", title="Gate PIN 4821", text="x", folder="Private")["id"]
        self.assertNotEqual(made.rpartition("/")[2], nid.rpartition("/")[2])

    def test_a_guess_by_another_case_or_as_a_folder(self):
        def shape(nid):
            return nid if "hidden-" not in nid else "hidden"
        self.put("Mine.md", "# Mine\n")
        for title in ("Gate pin", "gate pin", "GATE PIN"):
            right, wrong = (self.call("notes_create", title=f"{title} {n}", text="x", folder="Work")["id"] for n in (4821, 4822))
            self.assertEqual((shape(right), shape(wrong)), ("hidden", "hidden"))
        for folder in ("Work/Gate PIN 4821.md", "Work/Gate PIN 4822.md", "Work/Gate PIN 4821.md/x", "Work/Gate PIN 4822.md/x"):
            for name, more in (("notes_create", {"title": "Q", "text": "x"}), ("notes_move", {"note": "Mine.md"}), ("notes_list", {})):
                self.assertIn("is a note's", self.error(name, folder=folder, **more))
        self.assertFalse((self.notes / "Work/Gate PIN 4822.md").is_dir())
        self.said = []      # the titles and folders were its own words

    def test_undoing_a_trash_names_no_file(self):
        nid = self.gate()["id"]
        path = self.notes / "Work/Gate PIN 4821.md"
        self.call("notes_trash", note=nid)
        trash = changes.read()[-1]["id"]
        self.call("notes_create", title="Gate PIN 4821", text="Another.", folder="Work")       # its place taken: a guess
        undo.perform(trash, "undo")
        self.assertIn("Another.", path.read_text())
        self.assertEqual(path.with_name("Gate PIN 4821 2.md").read_text(), GATE)
        self.call("notes_trash", note=next(n["id"] for n in self.call("notes_list", limit=0)["notes"] if "garage" in n["excerpt"]))
        for f in (self.home / ".local/share/Trash/files").iterdir():
            f.unlink()
        for f in (self.home / ".local/share/Trash/info").iterdir():
            f.unlink()
        with self.assertRaises(ToolError) as e:
            undo.perform(changes.read()[-1]["id"], "undo")
        self.said.append(str(e.exception))
        self.assertIn("couldn't be put back", self.said[-1])

    def test_a_rename_is_undone_and_redone(self):
        """One whose name tells a code only as a file's: its title Claude has, so it may change it"""
        self.put("Gate pin 7391.md", "# Gate pin 7391\n\nBy the shed.\n")
        nid = self.call("notes_search", query="shed")["notes"][0]["id"]
        self.assertRegex(nid, ALIAS)
        self.assertRegex(self.call("notes_rename", note=nid, title="Front")["old_id"], ALIAS)
        entry = changes.read()[-1]["id"]
        for action, there, gone in (("undo", "Gate pin 7391.md", "Front.md"), ("redo", "Front.md", "Gate pin 7391.md"),
                                    ("undo", "Gate pin 7391.md", "Front.md")):
            undo.perform(entry, action)
            self.assertEqual(((self.notes / there).is_file(), (self.notes / gone).exists()), (True, False), action)
        self.assertEqual([p for p in self.notes.rglob("hidden-*")], [])
        self.assertEqual(self.call("notes_read", note=nid)["id"], nid)

    def test_a_guess_while_the_note_is_away(self):
        """In the trash or elsewhere, a new note at its place with the right code or a wrong one: all is told alike"""
        self.put("Work/Door code 7391.md", "By the shed.\n")
        for name, more in (("notes_trash", {}), ("notes_move", {"folder": "Private"})):
            told = []
            for guess in ("7391", "7392"):
                nid = next(n["id"] for n in self.call("notes_list", limit=0)["notes"] if "shed" in n["excerpt"])
                self.call(name, note=nid, **more)
                away = changes.read()[-1]["id"]
                new = self.call("notes_create", title=f"Door code {guess}", text="x", folder="Work")["id"]
                undo.perform(away, "undo")
                row = self.call("notes_search", query="shed")["notes"][0]
                told.append((row["title"], row["id"] == nid, self.call("notes_read", note=nid)["title"]))
                self.call("notes_trash", note=new)
                for p in (self.notes / "Work").glob("Door*"):
                    p.rename(p.with_name("Door code 7391.md"))
                self.call("notes_list")
                (self.home / ".local/state/nightdrive/notes/claude/aliases.json").unlink()
            self.assertEqual(told[0], told[1], name)
            self.assertEqual(told[0], ("Door code [code hidden]", True, "Door code [code hidden]"))

    def test_a_restore_that_fails_changes_nothing_in_the_trash(self):
        self.put("Plan.md", "# Plan\n\n![p](p.png)\n")
        picture = self.notes / "p.png"
        picture.write_bytes(b"one")
        self.call("notes_trash", note="Plan.md")
        self.put("Plan.md", "# Plan\n\nNew.\n")
        picture.write_bytes(b"two")
        entry = changes.read()[-1]["id"]
        with self.assertRaises(ToolError):
            undo.perform(entry, "undo")
        for f in (self.notes / "Plan.md", picture):
            f.unlink()
        undo.perform(entry, "undo")
        self.assertTrue((self.notes / "Plan.md").is_file())
        self.assertEqual(picture.read_bytes(), b"one")

    def test_a_search_in_a_heading_of_two_codes(self):
        self.put("Two.md", "# Alarm PIN 7391, door code 4821 2\n")
        self.assertEqual([self.call("notes_search", query=q)["count"] for q in ("alarm", "48", "73")], [1, 0, 0])

    def test_the_heading_in_its_text(self):
        for name in ("Tr0ub4dor&3", "Door code 4821 2"):
            self.put(f"{name}.md", f"# {name}\n\nBy the shed.\n")
            row = self.call("notes_search", query="shed")["notes"][0]
            self.assertRegex(row["id"], ALIAS)
            text = self.call("notes_read", note=row["id"])["text"]
            self.assertNotIn(name, text)
            self.assertTrue(text.startswith("# ") and text.endswith("\n\nBy the shed.\n"), text)
            self.assertEqual(self.call("notes_search", query=name)["count"], 0)
            self.said = [s for s in self.said if '"query"' not in s]        # its own words back
            self.assertIn("hidden from you", self.error("notes_rename", note=row["id"], title="Door"))
            (self.notes / f"{name}.md").unlink()

    def test_the_changes_log_gives_its_id(self):
        nid = self.gate()["id"]
        self.call("notes_append", note=nid, text="More.")
        self.assertEqual(undo.recent_changes({})["changes"][0]["arguments"]["note"], nid)

    def test_a_name_that_tells_it_without_a_heading(self):
        for name in ("Door code 4821", "Door code 4821 2"):
            self.put(f"{name}.md", "By the garage.\n")
            row = next(n for n in self.call("notes_list", limit=0)["notes"] if n["title"].startswith("Door"))
            self.assertRegex(row["id"], ALIAS)
            self.assertIn("[code hidden]", row["title"])
            # A title would name the file anew, and the code would be gone
            self.assertIn("hidden from you", self.error("notes_rename", note=row["id"], title="Door"))
            self.assertEqual(self.call("notes_search", query="door 48")["count"], 0)
            (self.notes / f"{name}.md").unlink()

    def test_a_link_to_it_in_another_note(self):
        self.put("Links.md", "# Links\n\n[gate](Work/Gate%20PIN%204821.md) and [it](<Work/Gate PIN 4821.md>)\n")
        self.call("notes_read", note="Links.md")
        self.call("notes_search", query="gate")

    def test_a_file_that_cant_be_read(self):
        nid = self.gate()["id"]
        path = self.notes / "Work/Gate PIN 4821.md"
        path.chmod(0)
        self.addCleanup(lambda: path.exists() and path.chmod(0o600))
        if not os.access(path, os.R_OK):
            self.assertNotIn("Traceback", self.error("notes_read", note=nid))

    def test_the_users_card_and_notification_say_which(self):
        nid = self.gate()["id"]
        tools = self.reg.visible()
        rows, ask = confirm.facts(tools["notes_trash"], {"note": nid})
        self.assertEqual(([r["text"] for r in rows], ask), (["Work/Gate PIN 4821.md"], True))
        for other in ("Top.md", "Gone.md", "Work/Gate PIN 4821.md", "Work/Gate PIN 4822.md"):
            self.assertEqual(confirm.facts(tools["notes_trash"], {"note": other}), ([], True))
        self.codes(True)        # the older id goes on
        self.assertEqual(len(confirm.facts(self.reg.visible()["notes_trash"], {"note": nid})[0]), 1)
        self.codes(False)
        self.call("notes_move", note=nid, folder="Private")
        self.assertEqual(changes.read()[-1]["notice"], "Moved the note Gate PIN [code hidden] to Private")
        self.call("notes_move", note="Top.md", folder="Private")
        self.assertEqual(changes.read()[-1]["notice"], "Moved the note Top to Private/Top.md")

    def test_the_open_note(self):
        self.own()
        self.on_show("Work/Gate PIN 4821.md")
        now = self.call("notes_open")
        self.assertRegex(now["note"], ALIAS)
        self.assertEqual(now["title"], "Gate PIN [code hidden]")
        done = self.call("notes_edit", note=now["note"], rev=now["rev"], edits=[{"old": "garage", "new": "shed"}])
        self.assertEqual(done["id"], now["note"])
        self.assertIn("shed", (self.notes / "Work/Gate PIN 4821.md").read_text())
        self.assertIn("hasn't been open", self.error("notes_edit", note="Work/Gate PIN 4821.md", rev=done["rev"], text="x"))

    def test_only_its_folder(self):
        """The folders used freely hold for the id too"""
        self.level("no")
        self.put("Shared/Gate PIN 4821.md", GATE)
        nid = self.free("notes_list", folder="Shared", limit=0)["notes"][0]["id"]
        self.free("notes_append", note=nid, text="More.")
        self.allow("Shared", "remove")
        self.allow("Work")
        self.refused("notes_read", "reaches outside", note=nid)


class Others(Case):
    def test_ids_are_paths(self):
        self.put("Work/Plan 2026.md", "# Plan 2026\n\nPIN: 4821\n")
        plain = ["Claude code v2 notes", "Verification plan q3", "Pin x13 to taskbar", "Code for esp32", "Koodi m2 max"]
        for name in plain:
            self.put(f"{name}.md", "x\n")
        ids = {n["id"] for n in self.call("notes_list", limit=0)["notes"]}
        self.assertTrue({"Top.md", "Work/Plan 2026.md", "Shared/Kernel.md", *(f"{n}.md" for n in plain)} <= ids)
        self.assertTrue(self.call("notes_read", note="Plan 2026")["path"].endswith("/Work/Plan 2026.md"))

    def test_a_name_that_doesnt_tell_the_titles_code(self):
        self.put("Work/Front.md", GATE)
        rows = {n["id"]: n["title"] for n in self.call("notes_list", limit=0)["notes"]}
        self.assertEqual(rows["Work/Front.md"], "Gate PIN [code hidden]")
        self.assertEqual(self.call("notes_read", note="Work/Front.md")["id"], "Work/Front.md")
        self.put("Work/Front.md", "# Gate password: hunter2xyz\n\nx\n")
        (self.notes / "Work/Front.md").rename(self.notes / "Work/Gate hunter2xyz.md")
        self.assertNotIn("hunter2", json.dumps(self.call("notes_list", limit=0)))

    def test_codes_given(self):
        self.codes(True)
        row = self.gate()
        self.assertEqual((row["id"], row["title"]), ("Work/Gate PIN 4821.md", "Gate PIN 4821"))
        self.assertIn("path", self.call("notes_read", note=row["id"]))
        self.assertEqual(self.call("notes_rename", note=row["id"], title="Gate PIN 4822")["id"], "Work/Gate PIN 4822.md")


class OpenNote(Case):
    """Notes' own Claude keeps to Notes' choice, though notes_open is listed whatever Notes' Access says"""
    TEXT = "# Door\n\nPIN: 4821\nCall the janitor.\n"

    def setUp(self):
        super().setUp()
        self.own()
        self.put("Door.md", self.TEXT)
        at = self.TEXT.index("4821")
        self.on_show("Door.md", [at, at + 4, "4821", True])

    def test_given(self):
        self.codes(True)
        now = self.call("notes_open")
        self.assertIn("PIN: 4821", now["text"])
        self.assertEqual(now["selection"]["text"], "4821")
        done = self.call("notes_edit", note="Door.md", rev=now["rev"], edits=[{"old": "PIN: 4821", "new": "PIN: 7391"}])
        self.assertIn("PIN: 7391", (self.notes / "Door.md").read_text())
        self.call("notes_edit", note="Door.md", rev=done["rev"], text="Nothing here.")
        self.assertEqual((self.notes / "Door.md").read_text(), "# Door\n\nNothing here.\n")

    def test_hidden(self):
        for access_to in ("allow", "no"):
            self.level(access_to, "allow", "allow")
            now = self.call("notes_open")
            self.assertEqual(now["selection"], {"hidden": True})
            self.assertIn("PIN: [code hidden]", now["text"])
            self.error("notes_edit", note="Door.md", rev=now["rev"], text="Nothing here.")
            self.error("notes_edit", note="Door.md", rev=now["rev"], edits=[{"old": "4821", "new": "1"}])
        self.assertNotIn("4821", " ".join(self.said))
        self.assertEqual((self.notes / "Door.md").read_text(), self.TEXT)


if __name__ == "__main__":
    unittest.main()
