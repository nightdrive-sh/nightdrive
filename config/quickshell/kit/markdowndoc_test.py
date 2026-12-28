#!/usr/bin/env python3
"""The kit's Markdown editor written in as it reads (#4092: MarkdownDoc.qml, MarkdownMarks.js, LiveMarkdown.js): the
marks are hidden, and the keys work around them as a word processor's would, while the file stays the Markdown typed.

Each case is the text with the cursor as | (or a selection as « »), the keys pressed, and the text and cursor after.
They run in one Quickshell (offscreen) with the editor in a config of its own, as markdowneditor_test.py runs it; the
keys go to the editor's own key handling (its help's, then its text's), as a press in the field would."""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICKSHELL = HERE.parent

# name: (text before, keys, text after). A key is a Qt key name ("Right"), "ctrl+B", "shift+Left", "type:abc",
# or "undo" / "redo".
CASES = {
    "right_to_bolds_end": ("Some **bol|d** x", ["Right"], "Some **bold|** x"),
    "right_over_a_closing_mark": ("Some **bol|d** x", ["Right", "Right"], "Some **bold** |x"),
    "left_into_bold": ("Some **bold** |x", ["Left"], "Some **bold|** x"),
    "left_over_an_opening_mark": ("Some **b|old**", ["Left", "Left"], "Some| **bold**"),
    "never_before_a_heading_mark": ("|# Title", [], "# |Title"),
    "left_from_a_heading_to_the_line_above": ("a\n# |T", ["Left"], "a|\n# T"),
    "right_to_the_next_lines_text": ("a|\n- b", ["Right"], "a\n- |b"),
    # A comment line (Story's draft markers) is shown as it is: the cursor steps into it as into any text
    "a_comment_line_is_text": ("a|\n<!-- draft d1 -->\nb", ["Right", "Right"], "a\n<|!-- draft d1 -->\nb"),
    "a_link_is_its_text": ("[a link](https://x.y/z)|.", ["Left", "Left"], "[a li|nk](https://x.y/z)."),
    # #6206: what is typed after <https://…> doesn't go into the address
    "typing_after_an_angled_address": ("see <https://a.b/c>|", ["Left", "Right", "type:."], "see <https://a.b/c>.|"),
    "typing_goes_on_in_bold": ("**ab|**", ["type:c"], "**abc|**"),
    "backspace_a_letter": ("**abc|**", ["Backspace"], "**ab|**"),
    "backspace_the_last_letter_takes_the_pair": ("a **b|** c", ["Backspace"], "a | c"),
    "backspace_keeps_the_cursor_in_bold": ("**ab** |c", ["Backspace", "type:x"], "**abx|**c"),
    "backspace_takes_a_heading_first": ("# |Title", ["Backspace"], "|Title"),
    "backspace_takes_a_list_mark_first": ("a\n- |b", ["Backspace"], "a\n|b"),
    # #4775: at an empty first line, not the next line's mark
    "backspace_at_an_empty_first_line": ("|\n# Title", ["Backspace"], "|\n# Title"),
    "backspace_joins_lines": ("one\n|two", ["Backspace"], "one|two"),
    "delete_joins_the_next_item": ("- a|\n- b", ["Delete"], "- a|b"),
    "delete_over_a_mark": ("a|**b**c", ["Delete"], "a|c"),
    "enter_goes_on_with_a_list": ("- milk|", ["Return", "type:eggs"], "- milk\n- eggs|"),
    "enter_on_an_empty_item_ends_the_list": ("- milk\n- |", ["Return"], "- milk\n|"),
    "enter_goes_on_with_tasks": ("- [x] a|", ["Return"], "- [x] a\n- [ ] |"),
    "enter_in_bold_closes_and_opens_it": ("**ab|cd**", ["Return"], "**ab**\n**|cd**"),
    "enter_after_bold": ("**ab|** c", ["Return"], "**ab**\n| c"),
    "enter_at_a_headings_end": ("# T|", ["Return"], "# T\n|"),
    "enter_in_a_heading": ("# Ti|tle", ["Return"], "# Ti\n# |tle"),
    "enter_at_a_headings_start": ("# |T", ["Return"], "\n# |T"),
    "enter_goes_on_with_a_quote": ("> a|", ["Return"], "> a\n> |"),
    "enter_on_an_empty_quote_ends_it": ("> a\n> |", ["Return"], "> a\n|"),
    "typing_over_a_selection_keeps_its_marks": ("x **a«b** y»z", ["type:Q"], "x **aQ|**z"),
    "a_whole_pair_selected_goes": ("x «**ab**» y", ["Backspace"], "x | y"),
    "its_text_selected_takes_the_pair": ("x **«ab»** y", ["Delete"], "x | y"),
    "a_heading_keeps_its_mark": ("# «Title»", ["type:New"], "# New|"),
    "ctrl_b_on_a_word": ("some wo|rd", ["ctrl+B"], "some **«word»**"),
    "ctrl_b_again_unbolds": ("some **«word»**", ["ctrl+B"], "some «word»"),
    "ctrl_b_between_words_then_typing": ("a |", ["ctrl+B", "type:x"], "a **x|**"),
    "ctrl_b_left_empty_goes": ("a | b", ["ctrl+B", "Right"], "a  |b"),
    "ctrl_i": ("«word»", ["ctrl+I"], "_«word»_"),
    "ctrl_b_over_lines_leaves_their_marks": ("«a\n# b»", ["ctrl+B"], "**«a**\n# **b**»"),
    "ctrl_b_from_the_line_above_a_heading": ("- t\n\n## n|", ["shift+Left", "shift+Left", "ctrl+B"], "- t\n\n## **«n»**"),
    "ctrl_2_heading": ("Tit|le", ["ctrl+2"], "## Tit|le"),
    "ctrl_2_again_plain": ("## Tit|le", ["ctrl+2"], "Tit|le"),
    "ctrl_1_from_another_level": ("### T|", ["ctrl+1"], "# T|"),
    "ctrl_0_plain": ("# T|", ["ctrl+0"], "T|"),
    "tab_nests_an_item": ("- a\n- b|", ["Tab"], "- a\n  - b|"),
    "tab_elsewhere_is_a_tab": ("a|", ["Tab"], "a\t|"),
    "undo_a_word": ("|", ["type:hello", "type: ", "type:world", "undo"], "hello |"),
    "undo_then_redo": ("|", ["type:hello", "undo", "redo"], "hello|"),
    "undo_a_format_whole": ("«word»", ["ctrl+B", "undo"], "«word»"),
    "backspaces_are_one_step": ("abc|", ["Backspace", "Backspace", "undo"], "abc|"),
    "word_backspace_keeps_marks": ("x **ab|** c", ["alt+Backspace"], "x | c"),
    "shift_right_selects_over_marks": ("a|**b**", ["shift+Right"], "a«**b»**"),
    # A picture (#4141) is one character to the keys: pic.png is beside the test's file (PICTURES)
    "right_over_a_picture": ("a|![](pic.png)b", ["Right"], "a![](pic.png)|b"),
    "left_over_a_picture": ("a![](pic.png)|b", ["Left"], "a|![](pic.png)b"),
    "never_inside_a_picture": ("a![](pi|c.png)b", [], "a![](pic.png)|b"),
    "backspace_takes_a_picture": ("a![](pic.png)|b", ["Backspace"], "a|b"),
    "delete_takes_a_picture": ("a|![](pic.png)b", ["Delete"], "a|b"),
    "undo_brings_a_picture_back": ("a![](pic.png)|b", ["Backspace", "undo"], "a![](pic.png)|b"),
    "a_selection_into_a_picture_takes_it": ("«a![]»(pic.png)b", ["Backspace"], "|b"),
    "typing_after_a_picture": ("![alt](pic.png)|", ["type:x"], "![alt](pic.png)x|"),
    "shift_left_selects_a_picture": ("a![](pic.png)|", ["shift+Left"], "a«![](pic.png)»"),
    "a_picture_on_the_web_is_a_link": ("![](https://x.y/p.png)|", ["Left"], "![](https://x.y/p.png|)"),
}

SHELL = r'''
import QtQuick
import Quickshell
import qs
import qs.kit
import "kit/Markdown.js" as Markdown
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 700; implicitHeight: 500
        AppLook { id: look }
        MarkdownEditor { id: ed; width: w.width; height: w.height; c: look; command: ["true"]; filePath: "%(pictures)s/note.md" }
        // Notes' reading view's text, as NoteView has it: the editor lays a note out as it does
        AppText { id: reading; visible: false; width: 600; c: look; rich: true; font.pixelSize: Theme.size.text; lineHeight: 1.35 }
        readonly property var cases: %(cases)s
        function key(d, k) {
            let mods = 0, name = k, text = ""
            if (k.startsWith("type:")) {
                for (const ch of k.slice(5)) press(d, { key: 0, text: ch, modifiers: 0 })
                return
            }
            if (k === "undo") { d.undo(); return }
            if (k === "redo") { d.redo(); return }
            for (const [p, m] of [["ctrl+", Qt.ControlModifier], ["shift+", Qt.ShiftModifier], ["alt+", Qt.AltModifier]])
                if (name.startsWith(p)) { mods |= m; name = name.slice(p.length) }
            press(d, { key: Qt["Key_" + name], text: text, modifiers: mods })
        }
        // As the field's Keys.onPressed hands a press on: the help, then the text; one neither takes, the field's own
        function press(d, e) {
            e.accepted = false
            if (ed.key(e)) return
            console.warn("not taken: " + JSON.stringify(e))
        }
        function picture(d) {
            const a = d.selectionStart, b = d.selectionEnd, t = d.text
            if (a === b) return t.slice(0, a) + "|" + t.slice(a)
            return t.slice(0, a) + "«" + t.slice(a, b) + "»" + t.slice(b)
        }
        function run() {
            const out = {}
            const d = ed.doc
            for (const name in cases) {
                const c = cases[name]
                let t = c[0], a = t.indexOf("«"), b, cur = t.indexOf("|")
                if (a >= 0) { b = t.indexOf("»") - 1; t = t.replace("«", "").replace("»", "") }
                else t = t.replace("|", "")
                ed.load(name, t, a >= 0 ? a : cur)
                if (a >= 0) d.select(a, b)
                d.cursorMoved()
                for (const k of c[1]) key(d, k)
                out[name] = picture(d)
            }
            // The page: every character at its place, the hidden marks of no width
            const md = "# Title\n\nSome **bold** and [a link](https://x.y/z).\n\n- one\n  - two\n- [ ] task\n\n> quote\n\n```\ncode\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |"
            ed.load("page", md, 0)
            out.lengths = [md.length, d.area.length]
            const r = p => d.area.positionToRectangle(p).x
            const at = md.indexOf("](")
            out.linkGap = r(at + "](https://x.y/z)".length) - r(at)
            const box = md.indexOf("task")
            const rect = d.area.positionToRectangle(box)
            d.tapBox(rect.x - 10, rect.y + rect.height / 2)
            out.ticked = d.text.indexOf("- [x] task") >= 0
            key(d, "ctrl+shift+M")
            out.rawGap = r(at + "](https://x.y/z)".length) - r(at)
            out.raw = d.raw
            // Each line where reading has it (after ⌘⇧M above: formatted again)
            key(d, "ctrl+shift+M")
            const note = "Para one\nits second line\n\nNext para\n\n## Packing\n\n- Warm\n  - wool\n- Skis\n\nAfter\n\n- [ ] task\n- [x] done\n\n> quote\n\n```\ncode\n```\n\n1. first\n\n### Small\nUnder it **bold**"
            reading.content = Markdown.html(note, look)
            ed.width = reading.width + 2 * ed.margin
            ed.load("layout", note, 0)
            const rt = reading.getText(0, reading.length)
            out.layout = {}
            for (const p of ["Para one", "its second", "Next para", "Packing", "Warm", "wool", "Skis", "After", "task", "done", "quote", "code", "first", "Small", "Under it"]) {
                const a = reading.positionToRectangle(rt.indexOf(p)), b = d.area.positionToRectangle(note.indexOf(p))
                out.layout[p] = [Math.round(a.y * 10) / 10, Math.round(b.y * 10) / 10]
            }
            ed.width = Qt.binding(() => w.width)
            // The app's own part kept out of the text (Notes' title, which its header shows)
            ed.split = t => { const m = t.match(/^# \w+\n\n/); return m ? m[0].length : 0 }
            ed.load("head", "# T\n\nbody", -1)
            out.head = [ed.text, ed.cursor, d.text]
            key(d, "type:!")
            ed.outside("# U\n\nbody")          // renamed elsewhere while "!" is unsaved: no conflict
            out.renamed = [ed.text, ed.conflicted, ed.dirty]
            ed.split = null
            // A search's words marked, and #tags as links for the app (Notes, #4136): every character still at its place
            const tagged = "Find the #work word, and `word` in code"
            ed.words = ["word"]; ed.tagLinks = true
            ed.load("words", tagged, 0)
            const tr = d.area.positionToRectangle(tagged.indexOf("#work") + 2)
            out.words = [d.area.length === tagged.length, (d.area.text.match(/background-color/g) || []).length,
                         d.area.linkAt(tr.x + 1, tr.y + tr.height / 2)]
            ed.words = []; ed.tagLinks = false
            out.unmarked = [(d.area.text.match(/background-color/g) || []).length, d.area.linkAt(tr.x + 1, tr.y + tr.height / 2)]
            // A task's number as a link (Tasks' note, #5003, #6058), a bare address one of its own; a colour none
            const numbered = "**#6051** (#6052) https://a.b/c#6053 #719800"
            const linkOf = (s, i = 2) => { const r = d.area.positionToRectangle(numbered.indexOf(s) + i); return d.area.linkAt(r.x + 1, r.y + r.height / 2) }
            ed.numberLinks = true
            ed.load("numbers", numbered, 0)
            out.numbers = [linkOf("#6051"), linkOf("#6052"), linkOf("https", 9), linkOf("#6053"), linkOf("#719800")]
            ed.numberLinks = false
            // Comment lines hidden (Story's draft markers, #4208): every character at its place; the opening one
            // see-through, keeping its room, the closing one none; shown again with the cursor on it
            const drafted = "a\n<!-- draft d1: T -->\nb\n<!-- /draft d1 -->\nc"
            ed.hideComments = true
            ed.load("comments", drafted, 0)
            const ly = q => d.area.positionToRectangle(drafted.indexOf(q)).y
            const seeThrough = () => (d.area.text.match(/color:transparent/g) || []).length
            const hidden = ly("c") - ly("b")
            out.comments = [d.area.length === drafted.length, seeThrough()]
            ed.moveTo(drafted.indexOf("<!-- draft") + 1)
            d.cursorMoved()
            out.comments.push(seeThrough())
            ed.hideComments = false
            out.comments.push(hidden < ly("c") - ly("b"), hidden, ly("c") - ly("b"))
            // Tables drawn as tables (#5263): every character at its place, the table's first one a room as tall as the
            // table drawn over it, the rest hidden; with the cursor in it, its Markdown
            const tabled = "a\n\n| x | y |\n|---|:-:|\n| **1** | 2 |\n\nb"
            ed.load("tables", tabled, 0)
            const ty = q => d.area.positionToRectangle(tabled.indexOf(q)).y
            const tableHeight = ed.tables.size(tabled.split("\n").slice(2, 5))[1]
            out.tables = [d.area.length === tabled.length, d.tables.length, d.tables[0].drawn,
                          (d.area.text.match(/<img/g) || []).length, Math.round(ty("b") - ty("| x")), Math.round(tableHeight)]
            // A search's word marked in a drawn one
            ed.words = ["x"]
            const marked = ed.tables.html(tabled.split("\n").slice(2, 5).join("\n")).indexOf("background-color") >= 0
            ed.words = []
            // A selection from below that ends in its hidden rows: its Markdown shown, nothing selected unseen
            ed.moveTo(tabled.indexOf("b"))
            d.area.moveCursorSelection(tabled.indexOf("| **1**") + 3, TextEdit.SelectCharacters)
            const selectedIn = d.tables[0].drawn
            ed.moveTo(tabled.indexOf("b"))
            out.tables.push(marked, selectedIn, d.tables[0].drawn)
            ed.moveTo(tabled.indexOf("| **1**") + 2)
            d.cursorMoved()
            out.tables.push(d.tables[0].drawn, d.area.length === tabled.length, (d.area.text.match(/<img/g) || []).length)
            // Where a link is read from: the file's folder (base), ./ and ../ from the file's, a web address not at all
            const u = d.imageUrl
            out.urls = [u("a b.png"), u("../up.png"), u("/abs/p.png"), u("https://x.y/p.png"), u("file:///f%%20g.png")]
            ed.imageBase = "/story"
            out.urls.push(u("Images/a.png"), u("./here.png"))
            ed.imageBase = ""
            // A change the field makes itself (an input method's text): into the Markdown once it is done
            ed.load("native", "ab", 1)
            d.area.insert(1, "X")
            Qt.callLater(() => {
                out.native = picture(d)
                // Pictures last: their sizes are learnt as they load
                const pics = "x\n![](pic.png)\n![wide](sub/wide%%20one.png)\ny ![](gone.png)"
                ed.load("pictures", pics, 0)
                w.out = out
                settle.start()
            })
        }
        property var out: null
        // The pictures once each is drawn its size or known missing (or after 5 s, which fails the test)
        Timer {
            id: settle; interval: 50; repeat: true
            property int tries: 0
            onTriggered: {
                const d = ed.doc
                if (++tries < 100 && Object.keys(ed.images.sizes).length < 3) return
                stop()
                Qt.callLater(() => { w.pictures(w.out); w.pasting() })
            }
        }
        // ⌘V of a picture (the test's wl-paste gives one) and of a picture file's path: each copied and linked
        function pasting() {
            ed.load("pasting", "a", 1)
            key(ed.doc, "ctrl+V")
            pasted.step = 0; pasted.start()
        }
        Timer {
            id: pasted; interval: 50; repeat: true
            property int step: 0
            property int tries: 0
            onTriggered: {
                const d = ed.doc
                if (++tries < 100 && d.text.indexOf("](") < 0) return
                tries = 0
                if (step === 0) {
                    w.out.pasted = w.picture(d)
                    step = 1
                    ed.load("pasting2", "b", 1)
                    w.out.pathTaken = d.imagePaste("%(pictures)s/sub/wide one.png")
                    return
                }
                stop()
                w.out.pastedPath = w.picture(d)
                console.warn("RESULT " + JSON.stringify(w.out)); Qt.quit()
            }
        }
        function pictures(out) {
            const d = ed.doc
            const pics = d.text
            // Pictures (#4141): each drawn as one character, its own size or the text's width at most
            const pa = d.area.positionToRectangle(pics.indexOf("![](")), pb = d.area.positionToRectangle(pics.indexOf("![](") + 1)
            const wa = d.area.positionToRectangle(pics.indexOf("![wide")), wb = d.area.positionToRectangle(pics.indexOf("![wide") + 1)
            out.pictures = { lengths: [pics.length, d.area.length], count: d.images.length, imgs: (d.area.text.match(/<img/g) || []).length,
                             small: [Math.round(pb.x - pa.x), Math.round(pa.height)], wide: [Math.round(wb.x - wa.x), Math.round(wa.height), Math.round(d.area.width)],
                             hit: !!d.imageAt(pa.x + 10, pa.y + pa.height / 2), miss: !!d.imageAt(pb.x + 30, pa.y + pa.height / 2),
                             urls: d.images.map(i => i.url.replace("file://%(pictures)s", "")) }
            key(d, "ctrl+shift+M")
            out.pictures.raw = [(d.area.text.match(/<img/g) || []).length, d.area.length]
            key(d, "ctrl+shift+M")
        }
        Timer { running: true; interval: 100; onTriggered: w.run() }
        Timer { running: true; interval: 20000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
    }
}
'''


# The clipboard as wl-paste has it: a picture (and a browser's HTML beside it)
WL_PASTE = """#!/bin/sh
case "$*" in
  *--list-types*) printf 'text/html\\nimage/png\\n' ;;
  *image/png*) cat '%s' ;;
esac
"""


def png(w, h):
    """A plain grey picture of w x h, as a PNG"""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + b"\x80" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class Copy(unittest.TestCase):
    """markdown_image.py: pictures put in a text, copied beside it (#4141)"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.story = self.tmp / "story"
        self.story.mkdir()
        self.src = self.tmp / "Downloads"
        self.src.mkdir()

    def test_editor_and_script_know_the_same_pictures(self):
        # #4775: MarkdownImages.qml takes a paste of files as pictures by its exts, the script copies them by EXTS
        qml = re.search(r"exts: /\\.\((.*?)\)\$/i", (HERE / "MarkdownImages.qml").read_text()).group(1)
        script = re.search(r"^EXTS = \((.*?)\)$", (HERE / "markdown_image.py").read_text(), re.M).group(1)
        names = {n.strip(' ".') for n in script.split(",")}
        self.assertEqual({n for n in names if not re.fullmatch(qml, n)}, set())
        self.assertTrue(all(any(re.fullmatch(alt, n) for n in names) for alt in qml.split("|")))

    def add(self, *files, folder=None, base=None):
        run = subprocess.run([sys.executable, "-I", str(HERE / "markdown_image.py"), "add",
                              "--dir", str(folder or self.story / "Images"), "--base", str(base or self.story), "--", *map(str, files)],
                             capture_output=True, text=True, check=True)
        return json.loads(run.stdout)

    def test_a_picture_is_copied_and_linked(self):
        (self.src / "my cat (1).png").write_bytes(png(2, 2))
        self.assertEqual(self.add(self.src / "my cat (1).png")["links"], ["Images/my%20cat%20%281%29.png"])
        self.assertTrue((self.story / "Images" / "my cat (1).png").is_file())

    def test_the_same_picture_again_is_not_copied_twice(self):
        (self.src / "a.png").write_bytes(png(2, 2))
        self.add(self.src / "a.png")
        self.assertEqual(self.add(self.src / "a.png")["links"], ["Images/a.png"])
        self.assertEqual(sorted(p.name for p in (self.story / "Images").iterdir()), ["a.png"])

    def test_another_of_the_same_name_keeps_both(self):
        (self.story / "Images").mkdir()
        (self.story / "Images" / "a.png").write_bytes(png(3, 3))
        (self.src / "a.png").write_bytes(png(2, 2))
        self.assertEqual(self.add(self.src / "a.png")["links"], ["Images/a%202.png"])

    def test_one_in_the_folder_already_stays_where_it_is(self):
        (self.story / "Ch").mkdir()
        (self.story / "Ch" / "map.jpg").write_bytes(b"x")
        self.assertEqual(self.add(self.story / "Ch" / "map.jpg")["links"], ["Ch/map.jpg"])
        self.assertFalse((self.story / "Images").exists())

    def test_beside_the_file_with_letters_kept(self):
        (self.src / "kesä.webp").write_bytes(b"x")
        r = self.add(self.src / "kesä.webp", folder=self.story, base=self.story)
        self.assertEqual(r["links"], ["kesä.webp"])

    def test_the_clipboards_picture_is_saved(self):
        stub = self.tmp / "bin"
        stub.mkdir()
        (self.src / "shot.png").write_bytes(png(4, 4))
        (stub / "wl-paste").write_text(WL_PASTE % (self.src / "shot.png"))
        (stub / "wl-paste").chmod(0o755)
        run = subprocess.run([sys.executable, "-I", str(HERE / "markdown_image.py"), "paste", "--dir", str(self.story / "Images"),
                              "--base", str(self.story)], capture_output=True, text=True, check=True,
                             env=dict(os.environ, PATH=f"{stub}:{os.environ.get('PATH', '')}"))
        link = json.loads(run.stdout)["links"][0]
        self.assertRegex(link, r"^Images/pasted-\d{8}-\d{6}\.png$")
        self.assertEqual((self.story / link).read_bytes(), png(4, 4))

    def test_what_isnt_a_picture_is_skipped(self):
        (self.src / "notes.pdf").write_bytes(b"x")
        self.assertEqual(self.add(self.src / "notes.pdf", self.src / "gone.png"), {"links": [], "skipped": ["notes.pdf", "gone.png"]})


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Doc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            app.mkdir()
            (app / "kit").symlink_to(HERE)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            pictures = Path(tmp) / "notes"
            (pictures / "sub").mkdir(parents=True)
            (pictures / "pic.png").write_bytes(png(120, 60))
            (pictures / "sub" / "wide one.png").write_bytes(png(2000, 100))
            (app / "shell.qml").write_text(SHELL % {"cases": json.dumps(CASES), "pictures": pictures})
            # A wl-paste of the test's own, whose clipboard holds a picture: never the desktop's
            stub = Path(tmp) / "bin"
            stub.mkdir()
            (stub / "wl-paste").write_text(WL_PASTE % (pictures / "pic.png"))
            (stub / "wl-paste").chmod(0o755)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", PATH=f"{stub}:{os.environ.get('PATH', '')}")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found or found.group(1) == "{}":
            raise AssertionError("MarkdownDoc didn't run:\n" + log)
        cls.out = json.loads(found.group(1))
        cls.out["pictures_dir"] = str(pictures)
        cls.log = log

    def test_cases(self):
        for name, (_, keys, after) in CASES.items():
            with self.subTest(name, keys=keys):
                self.assertEqual(self.out[name], after)

    def test_every_character_keeps_its_place(self):
        self.assertEqual(self.out["lengths"][0], self.out["lengths"][1])

    def test_hidden_marks_take_no_room(self):
        self.assertLess(abs(self.out["linkGap"]), 0.5)

    def test_the_markdown_shows_with_ctrl_shift_m(self):
        self.assertTrue(self.out["raw"])
        self.assertGreater(self.out["rawGap"], 20)

    def test_a_click_on_a_box_ticks_it(self):
        self.assertTrue(self.out["ticked"])

    def test_lines_are_where_reading_has_them(self):
        # Within 1 px, but from a list of task boxes alone on: reading's is a table, its rows the box glyph's height
        for probe, (reading, editing) in self.out["layout"].items():
            with self.subTest(probe):
                self.assertLess(abs(reading - editing), 3 if probe in ("done", "quote", "code", "first", "Small", "Under it") else 1, f"reading {reading}, writing {editing}")

    def test_the_apps_part_stays_out_of_the_text(self):
        self.assertEqual(self.out["head"], ["# T\n\nbody", 9, "body"])

    def test_the_apps_part_changed_elsewhere_keeps_what_is_written(self):
        self.assertEqual(self.out["renamed"], ["# U\n\nbody!", False, True])

    def test_the_fields_own_change_goes_into_the_markdown(self):
        self.assertEqual(self.out["native"], "aX|b")

    def test_search_words_are_marked_and_tags_are_links(self):
        # Every character at its place; the word marked twice (its text and in code); the tag a link, "tag:NAME"
        self.assertEqual(self.out["words"], [True, 2, "tag:work"])
        self.assertEqual(self.out["unmarked"], [0, ""])

    def test_task_numbers_as_links(self):
        """A bare address after them is a link of its own, whole (#6058)"""
        self.assertEqual(self.out["numbers"], ["tag:6051", "tag:6052", "https://a.b/c#6053", "https://a.b/c#6053", ""])

    def test_comment_lines_hidden(self):
        # Every character at its place, the opening marker see-through, the closing one taking less room than shown;
        # with the cursor on the opening one it shows
        self.assertEqual(self.out["comments"][:4], [True, 1, 0, True], self.out["comments"])

    def test_tables_are_drawn_as_tables(self):
        same, count, drawn, imgs, room, height, marked, selected_in, drawn_after, drawn_in, same_in, imgs_in = self.out["tables"]
        self.assertEqual((same, count, drawn, imgs), (True, 1, True, 1))
        # The line after it below the whole table, with a block's gap and the blank line's nothing
        self.assertGreaterEqual(room, height)
        self.assertLess(room - height, 40)
        self.assertGreater(height, 40)                              # a header and a row, laid out as a table
        self.assertEqual((drawn_in, same_in, imgs_in), (False, True, 0))
        self.assertTrue(marked)                                     # a search's word marked in a cell
        self.assertEqual((selected_in, drawn_after), (False, True))  # a selection into it shows its Markdown

    def test_pictures_are_drawn_in_the_text(self):
        p = self.out["pictures"]
        self.assertEqual(p["lengths"][0], p["lengths"][1])          # each one character, its Markdown hidden
        self.assertEqual((p["count"], p["imgs"]), (2, 2))             # gone.png isn't there: its link shows
        self.assertEqual(p["small"][0], 120)                        # its own size
        self.assertGreaterEqual(p["small"][1], 60)
        width, height, column = p["wide"]
        self.assertLessEqual(width, column)                         # as wide as the text at most, its proportions kept
        self.assertGreater(width, column - 40)
        self.assertLess(abs(height - width / 20), 4)
        self.assertEqual(p["urls"], ["/pic.png", "/sub/wide%20one.png"])
        self.assertEqual((p["hit"], p["miss"]), (True, False))      # a click on one, not beside it

    def test_ctrl_v_puts_a_picture_in(self):
        self.assertRegex(self.out["pasted"], r"^a!\[\]\(pasted-\d{8}-\d{6}\.png\)\|$")
        # A picture's path (files copied in Files): under the file's folder already, so linked where it is
        self.assertTrue(self.out["pathTaken"])
        self.assertEqual(self.out["pastedPath"], "b![](sub/wide%20one.png)|")

    def test_ctrl_shift_m_shows_a_pictures_link(self):
        self.assertEqual(self.out["pictures"]["raw"], [0, self.out["pictures"]["lengths"][0]])

    def test_where_pictures_are_read_from(self):
        d = self.out["pictures_dir"]
        self.assertEqual(self.out["urls"], [
            f"file://{d}/a%20b.png", f"file://{d.rsplit('/', 1)[0]}/up.png", "file:///abs/p.png", "", "file:///f%20g.png",
            "file:///story/Images/a.png", f"file://{d}/here.png"])

    def test_no_key_falls_through(self):
        self.assertNotIn("not taken", self.log)

    def test_qt_finds_every_place(self):
        # A selection held while the text was set sent Qt to places in the old text
        self.assertNotIn("out of range", self.log)


if __name__ == "__main__":
    unittest.main()
