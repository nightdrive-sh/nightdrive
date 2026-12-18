#!/usr/bin/env python3
"""Claude's drafts in a story (#4118): `story draft` puts one in a file between its markers with an id never given
before, `drafts` lists them, `draft --replace` changes one's text and nothing around it; and the window's side
(app/Drafts.js), run in Quickshell offscreen: a line or a whole draft accepted or rejected, as changes to the text."""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "app"
TMP = tempfile.TemporaryDirectory()
os.environ["STORIES_DIR"] = str(Path(TMP.name) / "Stories")
os.environ["XDG_STATE_HOME"] = str(Path(TMP.name) / "state")
sys.path.insert(0, str(HERE))
import drafts  # noqa: E402
import story  # noqa: E402
from tree import Tree  # noqa: E402

SCENE = "# Dialogue\n\nThe station's lights hum.\n"
LINES = "**Darlene:** You're the tow guy.\n\n**Jack:** They do that.\n\n**Darlene:** Coffee's burnt.\n"


def run(*args, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(stdin.encode()))):
        code = story.main(list(args))
    return code, json.loads(out.getvalue()) if code == 0 and "--json" in args else out.getvalue(), err.getvalue()


class Command(unittest.TestCase):
    def setUp(self):
        self.name = self.id().rsplit(".", 1)[-1]
        code, made, err = run("new", self.name, "--json")
        self.assertEqual(code, 0, err)
        self.root = Path(made["path"])
        run("-p", self.name, "create", "Dialogue")
        self.file = self.root / "Dialogue.md"
        self.file.write_text(SCENE)

    def p(self, *args, stdin=""):
        return run("-p", self.name, *args, stdin=stdin)

    def test_a_draft_goes_at_the_end_between_its_markers(self):
        code, out, err = self.p("draft", "Dialogue.md", "--title", "Jack and Darlene meet", "--json", stdin="\n" + LINES)
        self.assertEqual(code, 0, err)
        self.assertEqual(out["draft"], "d1")
        self.assertEqual(self.file.read_text(), SCENE + "\n<!-- draft d1: Jack and Darlene meet -->\n" + LINES
                         + "<!-- /draft d1 -->\n")
        listed = self.p("drafts", "--json")[1]
        self.assertEqual([(d["id"], d["file"], d["lines"]) for d in listed], [("d1", "Dialogue.md", 3)])

    def test_a_draft_its_claude_wrote_is_a_card(self):
        """#5471: a new draft is a card in the story's conversation, by its id, when the story's Claude wrote it; one
        replaced is the same draft, and another Claude's (no NIGHTDRIVE_CHAT of this story's) is none"""
        import chat
        with mock.patch.object(chat.claude_chat, "added", return_value=True) as added:
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_CHAT": chat.key(self.root)}):
                self.p("draft", "Dialogue.md", "--title", "Jack and Darlene meet", stdin=LINES)
                self.p("draft", "Dialogue.md", stdin="Untitled")
                self.p("draft", "--replace", "d1", stdin="Shorter")
            added.assert_has_calls([mock.call(chat.key(self.root), [("d1", "Jack and Darlene meet")]),
                                    mock.call(chat.key(self.root), [("d2", "d2")])])
            self.assertEqual(added.call_count, 2)
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_CHAT": "story:/elsewhere"}):
                self.p("draft", "Dialogue.md", stdin="Three")
            self.assertEqual(added.call_count, 2)

    def test_after_a_line_with_blank_lines_around_it(self):
        self.p("draft", "Dialogue.md", "--after-line", "1", stdin="Two")
        self.assertEqual(self.file.read_text(), "# Dialogue\n\n<!-- draft d1 -->\nTwo\n<!-- /draft d1 -->\n\n"
                                                "The station's lights hum.\n")

    def test_an_id_is_never_given_twice(self):
        self.p("draft", "Dialogue.md", stdin="One")
        # Accepted: its markers gone, so no file holds d1 any more
        self.file.write_text(self.file.read_text().replace("<!-- draft d1 -->\n", "").replace("<!-- /draft d1 -->\n", ""))
        self.p("create", "Other")                                  # the tree saved again keeps the count
        self.assertEqual(self.p("draft", "Dialogue.md", "--json", stdin="Two")[1]["draft"], "d2")
        self.assertEqual(json.loads((self.root / ".story.json").read_text())["drafts"], 2)

    def test_replace_changes_the_draft_alone(self):
        self.p("draft", "Dialogue.md", stdin=LINES)
        self.file.write_text(self.file.read_text() + "\nMine, after it.\n")
        code, out, err = self.p("draft", "--replace", "d1", "--json", stdin="**Jack:** Shorter.")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.file.read_text(), SCENE + "\n<!-- draft d1 -->\n**Jack:** Shorter.\n<!-- /draft d1 -->\n"
                                                        "\nMine, after it.\n")

    def test_replace_of_a_draft_in_parts_keeps_the_line_accepted_between(self):
        text = "<!-- draft d4 -->\nA\n<!-- /draft d4 -->\n\nMine\n\n<!-- draft d4 -->\nC\n<!-- /draft d4 -->\n"
        self.assertEqual(drafts.replaced(text, "d4", "New"), "<!-- draft d4 -->\nNew\n<!-- /draft d4 -->\n\nMine\n")

    def test_what_isnt_a_draft(self):
        self.assertEqual(self.p("draft", "Dialogue.md", stdin="\n\n")[0], 1)
        self.assertEqual(self.p("draft", "Dialogue.md", stdin="<!-- /draft d9 -->")[0], 1)
        self.assertEqual(self.p("draft", "--replace", "d7", stdin="x")[0], 1)
        # An opening marker without its closing one is text, and so is a pair of two ids
        self.assertEqual(drafts.parts("<!-- draft d1 -->\nA\n"), [])
        self.assertEqual(drafts.parts("<!-- draft d1 -->\nA\n<!-- /draft d2 -->\n"), [])

    def test_a_title_stays_in_its_comment(self):
        self.p("draft", "Dialogue.md", "--title", "one -- two\nthree", stdin="A")
        self.assertIn("<!-- draft d1: one – two three -->", self.file.read_text())

    def test_the_tree_keeps_what_it_doesnt_know(self):
        self.p("draft", "Dialogue.md", stdin="A")
        tree = Tree(self.root)
        tree.save()
        self.assertEqual(json.loads((self.root / ".story.json").read_text())["drafts"], 1)


# The window's side: Drafts.js's changes applied as MarkdownEditor.edit applies them, each case's text and cursor
JS_SHELL = r'''
import QtQuick
import Quickshell
import "Drafts.js" as Drafts
ShellRoot {
    function apply(t, changes) {
        for (const c of changes)
            t = typeof c[1] === "string" ? t.slice(0, c[0]) + c[1] + t.slice(c[0]) : t.slice(0, c[0]) + t.slice(c[0] - c[1])
        return t
    }
    function lineOf(t, words) {
        const p = Drafts.parts(t)
        for (const part of p) for (const i of part.lines) if (t.split("\n")[i].indexOf(words) >= 0) return [part, i]
        return null
    }
    // After the config has loaded: a quit while it loads has no one to hear it
    Timer { running: true; interval: 10; onTriggered: run() }
    function run() {
        const T = %(text)s, out = {}
        for (const [name, words, accept] of [["acceptFirst", "A one", true], ["acceptMiddle", "B two", true],
                                              ["acceptLast", "C three", true], ["rejectFirst", "A one", false],
                                              ["rejectMiddle", "B two", false], ["rejectLast", "C three", false]]) {
            const [part, i] = lineOf(T, words)
            const r = Drafts.line(T, part, i, accept)
            const t = apply(T, r.changes)
            out[name] = [t, t.slice(r.cursor, r.cursor + 7)]
        }
        for (const accept of [true, false]) {
            const r = Drafts.draft(T, "d3", accept)
            out[accept ? "acceptAll" : "rejectAll"] = [apply(T, r.changes), r.cursor]
        }
        // One line after another with the cursor where each left it, then a draft in parts taken whole
        let t = T, at = T.indexOf("A one")
        for (let n = 0; n < 3; n++) { const a = Drafts.at(t, at); const r = Drafts.line(t, a.part, a.line, true); t = apply(t, r.changes); at = r.cursor }
        out.walk = t
        const split = apply(T, Drafts.line(T, lineOf(T, "B two")[0], lineOf(T, "B two")[1], true).changes)
        out.splitIds = Drafts.ids(split)
        out.splitAccepted = apply(split, Drafts.draft(split, "d3", true).changes)
        out.splitRejected = apply(split, Drafts.draft(split, "d3", false).changes)
        out.atMarker = Drafts.at(T, T.indexOf("<!-- draft")).line
        out.outside = Drafts.at(T, 2)
        console.warn("RESULT " + JSON.stringify(out))
        Qt.quit()
    }
}
'''

T = "# D\n\nThey met.\n\n<!-- draft d3: Meet -->\nA one\n\nB two\n\nC three\n<!-- /draft d3 -->\n\nAfter.\n"
OPEN, CLOSE = "<!-- draft d3: Meet -->\n", "<!-- /draft d3 -->\n"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "Drafts.js").symlink_to(APP / "Drafts.js")
            (app / "shell.qml").write_text(JS_SHELL % {"text": json.dumps(T)})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            done = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = done.stdout + done.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Drafts.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_a_line_accepted_is_text_where_it_was_and_the_cursor_on_the_next(self):
        self.assertEqual(self.out["acceptFirst"], ["# D\n\nThey met.\n\nA one\n\n" + OPEN + "B two\n\nC three\n" + CLOSE
                                                   + "\nAfter.\n", "B two\n\n"])
        self.assertEqual(self.out["acceptMiddle"], ["# D\n\nThey met.\n\n" + OPEN + "A one\n" + CLOSE + "\nB two\n\n"
                                                    + OPEN + "C three\n" + CLOSE + "\nAfter.\n", "C three"])
        self.assertEqual(self.out["acceptLast"], ["# D\n\nThey met.\n\n" + OPEN + "A one\n\nB two\n" + CLOSE
                                                  + "\nC three\n\nAfter.\n", "\n\nAfter"])

    def test_a_line_rejected_goes_with_the_gap_it_would_leave(self):
        self.assertEqual(self.out["rejectFirst"][0], "# D\n\nThey met.\n\n" + OPEN + "B two\n\nC three\n" + CLOSE + "\nAfter.\n")
        self.assertEqual(self.out["rejectMiddle"][0], "# D\n\nThey met.\n\n" + OPEN + "A one\n\nC three\n" + CLOSE + "\nAfter.\n")
        self.assertEqual(self.out["rejectLast"][0], "# D\n\nThey met.\n\n" + OPEN + "A one\n\nB two\n" + CLOSE + "\nAfter.\n")

    def test_the_whole_draft(self):
        self.assertEqual(self.out["acceptAll"][0], "# D\n\nThey met.\n\nA one\n\nB two\n\nC three\n\nAfter.\n")
        self.assertEqual(self.out["rejectAll"][0], "# D\n\nThey met.\n\nAfter.\n")

    def test_line_by_line_to_the_end(self):
        self.assertEqual(self.out["walk"], "# D\n\nThey met.\n\nA one\n\nB two\n\nC three\n\nAfter.\n")

    def test_a_draft_in_parts_is_one_draft(self):
        self.assertEqual(self.out["splitIds"], ["d3"])
        self.assertEqual(self.out["splitAccepted"], "# D\n\nThey met.\n\nA one\n\nB two\n\nC three\n\nAfter.\n")
        self.assertEqual(self.out["splitRejected"], "# D\n\nThey met.\n\nB two\n\nAfter.\n")

    def test_where_the_cursor_is(self):
        self.assertEqual(self.out["atMarker"], -1)
        self.assertIsNone(self.out["outside"])


if __name__ == "__main__":
    unittest.main()
