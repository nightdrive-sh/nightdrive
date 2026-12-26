#!/usr/bin/env python3
"""Claude beside the open note (#5131): `.github/ci/check.py --test plugins/notes/lib/note_chat_test.py`.
- What `tasks chat` is given: Notes' tools and tasks_add and no more (no trash, nothing that acts), as the registry lists them
  to this conversation, and no other session gets the two of its own.
- What it may change: only a note that was on show, only while it is the text it read, never its title, never a code hidden
  from it, never down to nothing; one write, and the undo puts back every byte.
- The selection and the cursor as the window gives them: characters, also past an emoji; a lost one is said, not guessed.
- The open note is read whatever Access says of the others; those follow it.
Nothing here starts Claude (plugins/tasks/lib/chat_test.py has the turn)."""

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
TMP = tempfile.TemporaryDirectory()
NOTES = Path(TMP.name) / "Notes"
os.environ.update(HOME=TMP.name, NOTES_DIR=str(NOTES), XDG_STATE_HOME=f"{TMP.name}/state")
sys.path.insert(0, str(HERE))
import hidden  # noqa: E402
import note_chat  # noqa: E402
import note_edit  # noqa: E402
import notes  # noqa: E402
from store import NoteError  # noqa: E402

sys.path.append(str(REPO / "config/mcp"))
import registry  # noqa: E402

PLAN = "# Plan\n\nBook the room 🎉 before Friday.\n\nThe summer trip is open.\n"


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


class Case(unittest.TestCase):
    def setUp(self):
        for d in (NOTES, Path(TMP.name) / "state"):
            subprocess.run(["rm", "-rf", "--", str(d)], check=True)
        NOTES.mkdir()
        self.plan = NOTES / "Plan.md"
        self.plan.write_text(PLAN)
        (NOTES / "Other.md").write_text("# Other\n\nNot on show.\n")
        claude = Path(TMP.name) / "claude"
        claude.write_text("#!/bin/sh\n")
        claude.chmod(0o755)
        patch = mock.patch.dict(os.environ, {"NIGHTDRIVE_CLAUDE": str(claude)})
        patch.start()
        self.addCleanup(patch.stop)
        self.claude = claude

    def show(self, **kw):
        note_chat.show_note("Plan.md", **kw)
        return note_edit.current()

    def change(self, rev=None, note="Plan.md", **how):
        return note_edit.change({"note": note, "rev": rev or note_edit.current()["rev"], **how})

    def refused(self, says, path=None, **kw):
        path = path or self.plan
        before = path.read_bytes()
        with self.assertRaisesRegex(NoteError, says):
            self.change(**kw)
        self.assertEqual(path.read_bytes(), before)


class Limits(Case):
    def test_say(self):
        a = note_chat.argv("say", ["--json", "--note=Plan.md", "--", "--note=Other.md", "shorter"])
        self.assertEqual(a[-5:], ["say", "notes", "--", "--note=Other.md", "shorter"])
        self.assertEqual(a[a.index("--only-tools") + 1], ",".join(note_chat.TOOLS))
        self.assertFalse([o for o in a[:-5] if o.startswith("--note")])
        self.assertEqual(list(Path(a[a.index("--dir") + 1]).iterdir()), [])     # nothing of the user's where it works
        self.assertEqual(note_chat.showing()["note"], "Plan.md")
        with self.assertRaises(NoteError):
            note_chat.argv("list", [])

    def test_an_answer_says_what_is_on_show(self):
        a = note_chat.argv("permit", ["--json", "--note=Other.md", "--answer=This one", "--", "allow"])
        self.assertEqual(a[-6:], ["--json", "--answer=This one", "permit", "notes", "--", "allow"])
        self.assertEqual(note_chat.showing()["note"], "Other.md")
        note_chat.argv("permit", ["--json", "--", "allow"])          # a card's Allow: what was on show stays
        self.assertEqual(note_chat.showing()["note"], "Other.md")

    def test_its_tools(self):
        self.assertEqual({t for t in note_chat.TOOLS if not t.startswith("notes_")}, {"tasks_add"})
        tools, problems = {}, []
        for plugin in ("notes", "tasks"):
            found, wrong = registry.read_file(REPO / "plugins" / plugin / "mcp.json", REPO / "plugins" / plugin, plugin)
            tools.update({t.name: t for t in found})
            problems += wrong
        self.assertEqual(problems, [])
        for name in note_chat.TOOLS:
            self.assertNotEqual(tools[name].right, "delete", name)
            self.assertNotEqual(tools[name].cls, "act", name)
        with mock.patch.dict(os.environ, {registry.ONLY: ",".join(note_chat.TOOLS)}):
            self.assertEqual({n for n, t in tools.items() if registry.here(t)}, set(note_chat.TOOLS))
        with mock.patch.dict(os.environ):
            os.environ.pop(registry.ONLY, None)
            self.assertEqual({n for n in note_chat.TOOLS if not registry.here(tools[n])}, {"notes_open", "notes_edit"})

    def test_access(self):
        """Notes' Read at No hides the other notes, not the one asked about; Modify at No leaves it as it is"""
        rules = registry.access.Access("normal", own={"notes": {"read": "no", "modify": "no"}})
        found, _ = registry.read_file(HERE.parent / "mcp.json", HERE.parent, "notes")
        left = {t.name for t in found if rules.decide(t.cls, t.area, t.right) != "no"} & set(note_chat.TOOLS)
        self.assertEqual(left, {"notes_open"})

    def test_can(self):
        def can():
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                note_chat.main(["can"])
            return json.loads(out.getvalue())
        self.assertEqual(can(), {"can": True, "why": ""})
        self.claude.unlink()
        self.assertFalse(can()["can"])
        self.assertIn("Claude Code", can()["why"])
        with self.assertRaises(NoteError):
            note_chat.argv("say", ["--", "Hi"])


class Reads(Case):
    def test_nothing_open(self):
        note_chat.show_note("")
        self.assertIsNone(note_edit.current()["note"])

    def test_the_note(self):
        now = self.show()
        self.assertEqual((now["note"], now["title"]), ("Plan.md", "Plan"))
        self.assertEqual(now["text"], PLAN.removeprefix("# Plan\n\n"))
        self.assertIsNone(now["selection"])

    def test_selection_past_an_emoji(self):
        start = PLAN.index("before Friday")
        now = self.show(selection=f"{start}:{start + 13}:{md5(PLAN)}")
        self.assertEqual(now["selection"]["text"], "before Friday")
        self.plan.write_text(PLAN.replace("Book", "First, book"))       # the user wrote on above it
        self.assertEqual(note_edit.current()["selection"], now["selection"])
        self.plan.write_text(PLAN.replace("before Friday", "soon"))
        now = note_edit.current()
        self.assertEqual((now["selection"], now["selection_lost"]), (None, True))
        self.refused("no selection", selected="x")

    def test_a_selection_of_another_text_is_lost(self):
        self.assertTrue(self.show(selection=f"9:12:{md5('old')}")["selection_lost"])

    def test_cursor(self):
        at = PLAN.index("The summer")
        now = self.show(cursor=f"{at}:{md5(PLAN)}")
        self.assertTrue(now["cursor"]["before"].endswith("before Friday.\n\n"))
        self.assertTrue(now["cursor"]["after"].startswith("The summer trip"))

    def test_codes_stay_hidden(self):
        text = "# Door\n\nPIN 4821\n\nCall the janitor.\n"
        self.plan.write_text(text)
        start = text.index("4821")
        now = self.show(selection=f"{start}:{start + 4}:{md5(text)}")
        self.assertNotIn("4821", json.dumps(now))
        self.assertEqual(now["selection"], {"hidden": True})


class Changes(Case):
    def test_edits(self):
        self.show()
        r = self.change(edits=[{"old": "before Friday", "new": "by Thursday"}, {"old": "The summer trip is open.\n", "new": ""}])
        self.assertEqual(self.plan.read_text(), "# Plan\n\nBook the room 🎉 by Thursday.\n\n")
        self.assertTrue(hidden.is_rev(r["rev"], self.plan, self.plan.read_text()))
        note_edit.unchange(r["id"], r["back"], r["md5"])
        self.assertEqual(self.plan.read_text(), PLAN)

    def test_all_or_nothing(self):
        self.show()
        self.refused("edit 2's old is in the note 0 times", edits=[{"old": "Book", "new": "Reserve"}, {"old": "nowhere", "new": ""}])
        self.refused("edit 1's old is in the note [2-9] times", edits=[{"old": "r", "new": ""}])
        self.refused("one of edits", edits=[{"old": "Book", "new": "x"}], text="y")

    def test_selected(self):
        start = PLAN.index("The summer")
        self.show(selection=f"{start}:{start + 24}:{md5(PLAN)}")
        self.change(selected="Trip: open.", selection=note_edit.current()["selection"]["id"])
        self.assertEqual(self.plan.read_text(), PLAN.replace("The summer trip is open.", "Trip: open."))

    def select(self, text, words):
        self.plan.write_text(text)
        at = text.index(words)
        return self.show(selection=f"{at}:{at + len(words)}:{md5(text)}")["selection"]

    def test_another_selection_meanwhile(self):
        """A line sent while a turn runs brings its own selection: the turn's text doesn't go there"""
        text = "# Plan\n\nAlpha long.\n\nBeta.\n"
        read = self.select(text, "Alpha long.")
        self.select(text, "Beta.")
        self.refused("something else selected", selected="Alpha.", selection=read["id"])
        self.refused("something else selected", selected="Alpha.")

    def test_the_selection_stays_the_users(self):
        """After a change it is Claude's text, never a like line elsewhere"""
        text = "# Plan\n\n- milk\n- eggs\n- milk\n"
        self.change(selected="- oat milk\n", selection=self.select(text, "- milk\n")["id"])
        now = note_edit.current()["selection"]
        self.assertEqual(now["text"], "- oat milk\n")
        self.change(selected="", selection=now["id"])
        self.assertEqual(self.plan.read_text(), "# Plan\n\n- eggs\n- milk\n")
        self.assertIsNone(note_edit.current()["selection"])
        self.select(text, "- milk\n")
        self.plan.write_text("# Plan\n\n- eggs\n- milk\n")         # taken out elsewhere
        self.assertTrue(note_edit.current()["selection_lost"])

    def test_the_title_stays(self):
        self.show()
        self.change(text="# Plan\n\nShort.")
        self.assertEqual(self.plan.read_text(), "# Plan\n\nShort.\n")
        self.refused("is in the note 0 times", edits=[{"old": "# Plan", "new": "# Mine"}])

    def test_an_empty_note_is_written_in(self):
        for was in ("# Plan", "# Plan\n", "# Plan\n\n"):
            self.plan.write_text(was)
            self.show()
            self.change(text="First.\n")
            self.assertEqual(self.plan.read_text(), "# Plan\n\nFirst.\n", repr(was))

    def test_what_the_user_wrote_since_is_kept(self):
        rev = self.show()["rev"]
        self.plan.write_text(PLAN + "Mine.\n")
        self.refused("has changed since", rev=rev, text="Short.")

    def test_a_conflict_is_the_users_to_settle(self):
        self.show(conflict=True)
        self.refused("two versions", text="Short.")

    def test_only_what_was_on_show(self):
        self.show()
        other = NOTES / "Other.md"
        self.refused("hasn't been open", path=other, note="Other.md", rev=hidden.rev(other, other.read_text()), text="x")
        note_chat.show_note("Other.md")          # the user goes on to another: the first may still be finished
        self.change(rev=hidden.rev(self.plan, PLAN), text="Short.")
        self.assertEqual(self.plan.read_text(), "# Plan\n\nShort.\n")

    def test_after_a_rename(self):
        self.show()
        with contextlib.redirect_stdout(io.StringIO()):
            notes.main(["rename", "--json", "--", "Plan.md", "Better"])
        self.assertEqual(note_edit.current()["note"], "Better.md")
        note_edit.change({"note": "Better.md", "rev": note_edit.current()["rev"], "text": "Short."})
        self.assertEqual((NOTES / "Better.md").read_text(), "# Better\n\nShort.\n")

    def test_a_hidden_code_is_never_written_over(self):
        self.plan.write_text("# Door\n\nPIN 4821\n\nCall the janitor today.\n")
        now = self.show()
        self.assertIn("hidden]", now["text"])
        self.refused("hides from you", text=now["text"].replace(" today", ""))
        self.change(edits=[{"old": " today", "new": ""}])
        self.assertEqual(self.plan.read_text(), "# Door\n\nPIN 4821\n\nCall the janitor.\n")

    def test_a_hidden_code_is_never_taken_out(self):
        text = "# Plan\n\nLong, long.\nPassword: hunter2xyz\nMore.\n"
        self.plan.write_text(text)
        self.show()
        self.refused("hidden from you", text="Short.\n")
        self.refused("hidden from you", edits=[{"old": "Password: ", "new": ""}])
        read = self.select(text, "Password: hunter2xyz\nMore.")
        self.assertEqual(read, {"hidden": True})
        self.refused("something else|hidden from you", selected="More.", selection="")

    def test_a_code_the_title_tells(self):
        self.plan.write_text("# Bank PIN\n\n4821\n")
        self.assertNotIn("4821", json.dumps(self.show()))

    def test_never_emptied(self):
        self.show()
        self.refused("empty the note", text=" \n")

    def test_windows_line_ends_stay(self):
        self.plan.write_bytes(b"# Plan\r\n\r\nOne.\r\nTwo.\r\n")
        self.show()
        r = self.change(edits=[{"old": "One.\nTwo.", "new": "One.\nTwo.\nThree."}])
        self.assertEqual(self.plan.read_bytes(), b"# Plan\r\n\r\nOne.\r\nTwo.\r\nThree.\r\n")
        note_edit.unchange(r["id"], r["back"], r["md5"])
        self.assertEqual(self.plan.read_bytes(), b"# Plan\r\n\r\nOne.\r\nTwo.\r\n")

    def test_not_utf8_is_left_alone(self):
        self.plan.write_bytes(b"# Plan\n\nCaf\xe9\n")
        note_chat.show_note("Plan.md")
        with self.assertRaisesRegex(NoteError, "UTF-8"):
            note_edit.current()

    def test_undo_is_refused_after_the_users_edit(self):
        self.show()
        r = self.change(text="Short.")
        self.plan.write_text("# Plan\n\nShort. Mine.\n")
        with self.assertRaisesRegex(NoteError, "changed since"):
            note_edit.unchange(r["id"], r["back"], r["md5"])
        with self.assertRaises(NoteError):
            note_edit.unchange(r["id"], "../showing.json", r["md5"])

    def test_through_the_registry(self):
        """As Claude's server runs it: the call, its answer (no undo file in it), and the undo's own command"""
        self.show()
        found, _ = registry.read_file(HERE.parent / "mcp.json", HERE.parent, "notes")
        tool = next(t for t in found if t.name == "notes_edit")
        args = {"note": "Plan.md", "rev": hidden.rev(self.plan, PLAN), "text": "Short."}
        registry.run.check(tool, args)
        answer = registry.run.run(tool, args)
        self.assertEqual(self.plan.read_text(), "# Plan\n\nShort.\n")
        undo = registry.run.undo_argv(tool, args, answer, {})
        self.assertNotIn("back", registry.run.finish(answer, tool.spec["reply"])["structuredContent"])
        _, err, status = registry.run.execute(tool, undo, None, 30)
        self.assertEqual((status, self.plan.read_text()), (0, PLAN), err)



class Cards(Case):
    """A note Claude makes in Notes' own conversation is a card there (#5471): notes_create, by the note's id. The
    window's own create (--md5, --untitled) and the same tool from another Claude add none"""
    def create(self, *argv, text="Some words.\n"):
        stdin = io.TextIOWrapper(io.BytesIO(text.encode()), encoding="utf-8")
        with mock.patch.object(sys, "stdin", stdin), contextlib.redirect_stdout(io.StringIO()):
            notes.main(["create", "--json", *argv])

    def test_a_card_for_its_note(self):
        with mock.patch.object(note_chat.claude_chat, "added", return_value=True) as added:
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_CHAT": "notes"}):
                self.create("--folder", "Ideas", "Trip")
                self.create("--md5", md5("# Kept\n"), "Kept", text="# Kept\n")
                self.create("--untitled")
            added.assert_called_once_with("notes", [("Ideas/Trip.md", "Trip")])
            added.reset_mock()
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_CHAT": "deck"}):
                self.create("Elsewhere")
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("NIGHTDRIVE_CHAT", None)
                self.create("A terminal's")
            added.assert_not_called()


if __name__ == "__main__":
    unittest.main()
