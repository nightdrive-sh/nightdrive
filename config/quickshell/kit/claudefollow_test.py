#!/usr/bin/env python3
"""A Claude thread stays at its newest line, and where you read back (#4637, #4150): `.github/ci/check.py --test
config/quickshell/kit/claudefollow_test.py`.

A long text pasted into the field, a message sent, a reply that grows and lines that come, over a long conversation with
rows of every height: at the newest the view stays there through all of them; scrolled up by the touchpad or the wheel
the rows in sight stay put, also as the view is made lower or higher (#5518), and back at the end it follows again. ClaudeThread itself runs in Quickshell offscreen, and
the numbers come back as JSON. The steps are random from a fixed seed: the view lost its end only now and then."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICKSHELL = HERE.parent

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 620; implicitHeight: 800
        AppLook { id: look }
        Item {
            id: pane
            anchors.fill: parent
            ClaudeThread {
                id: t; anchors.fill: parent; c: look; hasSession: true; where: "a"
                // An app's own under the thread (Forge's proposals, Mail's), which comes and goes as Claude proposes
                over: [ Rectangle { id: card; width: 10; height: 0 } ]
            }
        }
        TestEvent { id: events }

        property var list: null
        property var field: null
        property var touch: null
        property var toEnd: null
        property var out: ({ lost: [], moved: [], widths: [], steps: 0 })
        property var was: null
        property int seed: 3
        property int made: 0
        function rnd(n) { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 65536) % n }
        function words(n) { let s = ""; for (let i = 0; i < n; i++) s += "word" + i % 13 + (i % 9 === 8 ? ".\n\n" : " "); return s }
        function line() {
            const i = made++
            if (i % 5 === 3) return { role: "assistant", kind: "tool", text: "Bash: ls " + i }
            if (i % 4 === 0) return { role: "user", kind: "text", text: "you " + words(rnd(20) * (i % 8 ? 1 : 12)) }
            return { role: "assistant", kind: "text", text: "claude " + words(rnd(200)) + (rnd(3) ? "" : "\n```\n" + words(60) + "\n```\n") }
        }
        function find(it) {
            for (const k of it.children) {
                if (!list && k.verticalLayoutDirection === ListView.BottomToTop) { list = k; continue }
                if (!toEnd && k.shown !== undefined && k.follow !== undefined) toEnd = k
                if (!field && k.cursorRectangle !== undefined && !k.readOnly) field = k
                find(k)
            }
        }
        function add(l) { t.lines = t.lines.concat([l]) }
        // The newest row's end from the view's end: 0 at the newest
        function gap() {
            const it = list.itemAtIndex(0)
            return it ? Math.round(it.mapToItem(list, 0, it.height).y - list.height) : null
        }
        function op(long) {
            const r = rnd(9)
            if (r < 2) { const n = 1 + rnd(long ? 900 : 150); field.text = words(n); return "paste " + n }
            if (r === 2) { field.text = ""; return "clear" }
            if (r === 3) { const s = field.text || "hi"; field.text = ""; add({ role: "user", kind: "text", text: s, pending: "sent" }); return "send" }
            if (r === 4) { t.lines = t.lines.map(l => l.pending ? { role: "user", kind: "text", text: l.text } : l); return "arrived" }
            if (r === 5) { t.working = !t.working; return "working" }
            if (r === 6) {
                const a = t.lines.slice(), l = a[a.length - 1]
                a[a.length - 1] = Object.assign({}, l, { text: l.text + " " + words(rnd(200)) })
                t.lines = a
                return "grow"
            }
            add(line())
            return "line"
        }
        // A row in the view's middle and where it is, for a reader scrolled up
        property var held: null
        function hold() {
            let i = -1
            for (let y = list.height / 2; i < 0 && y > 0; y -= 10) i = list.indexAt(10, list.contentY + y)   // not between rows
            const it = i < 0 ? null : list.itemAtIndex(i)
            held = it ? { n: it.n, y: it.mapToItem(list, 0, 0).y } : null
        }
        function heldMoved() {
            for (let i = 0; held && i < list.count; i++) {
                const it = list.itemAtIndex(i)
                if (it && it.n === held.n) return Math.round(it.mapToItem(list, 0, 0).y - held.y)
            }
            return null
        }
        // The words in the view's middle, as a part of their row: what a reader keeps as the pane's width changes
        function middle() {
            const i = list.indexAt(10, list.contentY + list.height / 2), it = i < 0 ? null : list.itemAtIndex(i)
            return it ? { n: it.n, part: (list.contentY + list.height / 2 - it.y) / it.height, height: it.height } : null
        }
        function follows(name, long) {
            return { act: () => name + ": " + op(long), ok: () => gap() === 0, bad: () => "gap " + gap(), to: "lost" }
        }
        function comes() { return { act: () => { add(line()); return "line" }, ok: () => false, bad: () => heldMoved(), to: "moved", wait: 3 } }
        function set(name, f) { return { act: () => { f(); return name }, ok: () => false, wait: 12 } }
        // Done once the view holds no place any more, which is as soon as it rests
        function rested(name, f) { return { act: () => { f(); return name }, ok: () => ticks > 3 && !list.follow.place, bad: () => 0, wait: 600 } }
        function say(key, f) { return set(key, () => { out[key] = f() }) }

        property var steps: {
            const s = [set("open", () => {
                find(pane)
                touch = list.follow.touch
                const a = []
                for (let i = 0; i < 60; i++) a.push(line())
                t.lines = a
            })]
            for (let i = 0; i < 120; i++) s.push(follows("fits", false))
            for (let i = 0; i < 40; i++) s.push(follows("long", true))
            s.push(set("empty", () => { field.text = ""; t.working = false }))
            // A paste far longer than the pane
            s.push(set("paste", () => { field.forceActiveFocus(); field.insert(0, words(900)) }))
            s.push(say("pasted", () => {
                const r = field.cursorRectangle, y = field.mapToItem(pane, 0, r.y).y
                return { list: list.height, pane: pane.height, caret: y > list.height && y + r.height <= pane.height, gap: gap() }
            }))
            s.push(set("cleared", () => { field.text = "" }))
            s.push(say("cleared", () => ({ gap: gap(), top: field.mapToItem(pane, 0, 0).y, list: list.height })))
            // Reading back: the touchpad, then the wheel
            s.push(set("up", () => { for (let i = 0; i < 50; i++) { touch.scrollBy(50); list.forceLayout() } }))
            s.push(say("upGap", () => { hold(); return gap() }))
            for (let i = 0; i < 12; i++) s.push(comes())
            // The newest, out of sight, grows
            s.push(set("grow", () => { const a = t.lines.slice(); a[a.length - 1] = Object.assign({}, a[a.length - 1], { text: words(300) }); t.lines = a }))
            s.push(say("grown", () => heldMoved()))
            s.push(set("paste up", () => { field.text = words(900) }))
            s.push(set("clear up", () => { field.text = "" }))
            s.push(say("afterPaste", () => heldMoved()))
            // The view lower and higher again under a reader (#5518): a card under it, the working line, both with a
            // line that comes in the same turn. Laid out from the bottom, the rows moved with its end
            s.push(set("card", () => { card.height = 300 }))
            s.push(say("cardShown", () => heldMoved()))
            s.push(set("card gone", () => { card.height = 0 }))
            s.push(say("cardGone", () => heldMoved()))
            s.push(set("working", () => { t.working = true; add(line()) }))
            s.push(say("workingShown", () => heldMoved()))
            s.push(set("done", () => { t.working = false; add(line()) }))
            s.push(say("workingGone", () => ({ moved: heldMoved(), on: t.atEnd })))
            // The pane narrower, in steps as an animation has them, and wide again (#6339): every row wraps anew
            s.push(set("rest", () => {}))
            s.push(set("rest", () => {}))
            s.push(say("read", () => middle()))
            for (let i = 1; i <= 5; i++) s.push(set("narrower", () => { t.anchors.rightMargin = i * 60 }))
            s.push(set("rest", () => {}))
            s.push(say("readNarrow", () => middle()))
            s.push(set("rest", () => {}))
            s.push(set("wide", () => { t.anchors.rightMargin = 0 }))
            s.push(set("rest", () => {}))
            s.push(say("readWide", () => middle()))
            s.push(set("down", () => { for (let i = 0; i < 40; i++) { touch.scrollBy(-3000); list.forceLayout() } }))
            s.push(say("downGap", () => gap()))
            for (let i = 0; i < 12; i++) s.push(follows("back", true))
            s.push(set("empty", () => { field.text = "" }))
            for (let i = 0; i < 6; i++)
                s.push(set("wheel up", () => events.mouseWheel(list, 100, 100, Qt.NoButton, Qt.NoModifier, 0, 120, -1)))
            s.push(set("rest", () => {}))
            s.push(say("wheelGap", () => { hold(); return gap() }))
            for (let i = 0; i < 6; i++) s.push(comes())
            // The round ↓ (#4948): there while reading back, lines that came didn't pull the view down; a click glides to
            // the newest, it fades away there, and what comes next is followed
            s.push(say("button", () => ({ shown: toEnd.shown, opacity: toEnd.opacity, gap: gap(), on: t.atEnd })))
            s.push(set("click", () => events.mouseClick(toEnd, toEnd.width / 2, toEnd.height / 2, Qt.LeftButton, Qt.NoModifier, -1)))
            s.push(set("glide", () => {}))
            s.push(set("glide", () => {}))
            s.push(say("clicked", () => ({ shown: toEnd.shown, opacity: toEnd.opacity, gap: gap(), on: t.atEnd })))
            for (let i = 0; i < 4; i++) s.push(follows("after click", true))
            // ⌘End in the field does the same
            s.push(set("up again", () => { for (let i = 0; i < 30; i++) { touch.scrollBy(50); list.forceLayout() } }))
            s.push(say("upAgain", () => ({ shown: toEnd.shown, gap: gap() })))
            s.push(set("ctrl end", () => { field.forceActiveFocus(); events.keyClick(Qt.Key_End, Qt.ControlModifier, -1) }))
            s.push(set("glide", () => {}))
            s.push(set("glide", () => {}))
            s.push(say("keyed", () => ({ shown: toEnd.shown, gap: gap(), on: t.atEnd })))
            // A little way up, a card higher than that goes: the view keeps its distance from the end rather than
            // reaching it, where the next line would have it follow again
            s.push(set("card at end", () => { card.height = 300 }))
            s.push(set("up a little", () => { touch.scrollBy(80); list.forceLayout() }))
            s.push(set("card gone", () => { card.height = 0 }))
            s.push(say("littleGone", () => gap()))
            s.push(set("line", () => add(line())))
            s.push(say("littleLine", () => ({ on: t.atEnd, ahead: gap() !== 0 })))
            s.push(set("up", () => { for (let i = 0; i < 30; i++) { touch.scrollBy(50); list.forceLayout() } }))
            // Reading the upper part of a long newest reply
            s.push(set("end", () => { for (let i = 0; i < 80; i++) { touch.scrollBy(-3000); list.forceLayout() } }))
            s.push(set("long", () => add({ role: "assistant", kind: "text", text: words(300) })))
            s.push(set("up", () => { for (let i = 0; i < 8; i++) { touch.scrollBy(50); list.forceLayout() } }))
            s.push(say("halfGap", () => { hold(); return gap() }))
            for (let i = 0; i < 6; i++) s.push(comes())
            // Read anywhere, the pane any width at once: now and then a long row was let go and made again meanwhile
            for (let i = 0; i < 10; i++) {
                s.push(rested("somewhere", () => { for (let k = rnd(60); k > 0; k--) { touch.scrollBy(rnd(4) ? 60 : -60); list.forceLayout() } }))
                s.push(rested("width", () => { was = middle(); t.anchors.rightMargin = rnd(400) }))
                s.push(rested("compare", () => {
                    const m = middle()
                    out.widths.push(t.atEnd || !was || !m ? 0 : m.n !== was.n ? "row " + was.n + " to " + m.n : Math.round((m.part - was.part) * m.height))
                }))
            }
            s.push(set("full", () => { t.anchors.rightMargin = 0 }))
            s.push(set("another", () => { t.where = "b" }))
            s.push(say("another", () => gap()))
            return s
        }
        property int at: -1
        property int ticks: 0
        property string did: ""
        Timer {
            running: true; repeat: true; interval: 16
            onTriggered: {
                const s = w.steps[w.at]
                if (s) {
                    // A step is given time to settle: what counts is where the view comes to rest
                    if (!s.ok() && w.ticks++ < (s.wait || 10)) return
                    if (s.to && !s.ok() && s.bad() !== 0) w.out[s.to].push(w.did + ": " + s.bad())
                }
                w.ticks = 0
                if (++w.at >= w.steps.length) {
                    w.out.steps = w.at
                    console.warn("RESULT " + JSON.stringify(w.out))
                    Qt.quit()
                    running = false
                    return
                }
                w.did = w.at + " " + w.steps[w.at].act()
            }
        }
    }
}
'''

# The big preview is a layer over the screen, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ClaudeFollow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "kit").mkdir()
            for f in HERE.iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit" / "AppImagePreview.qml").write_text(PREVIEW)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "ClipCopy.qml", "Spin.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            # A ceiling for a hang: half a minute alone, several times that on CI's one core beside others
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=270)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("ClaudeThread didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_at_the_newest_it_stays_there(self):
        self.assertEqual(self.r["lost"], [], "the newest line left the view's end")

    def test_a_long_paste_leaves_the_conversation_in_sight(self):
        p = self.r["pasted"]
        self.assertGreater(p["list"], p["pane"] * 0.3, p)
        self.assertTrue(p["caret"], "the caret is in sight in the field")
        self.assertEqual(p["gap"], 0)
        self.assertEqual(self.r["cleared"]["gap"], 0)
        self.assertGreater(self.r["cleared"]["top"], self.r["cleared"]["list"], "the emptied field is at its start")

    def test_a_pane_of_another_width_keeps_what_is_read(self):
        read, narrow, wide = (self.r[k] for k in ("read", "readNarrow", "readWide"))
        self.assertGreater(narrow["height"], read["height"], "the row wrapped anew")
        for now in (narrow, wide):
            self.assertEqual(now["n"], read["n"], self.r)
            self.assertAlmostEqual(now["part"], read["part"], delta=0.05)
        self.assertEqual([w for w in self.r["widths"] if w not in (-1, 0, 1)], [])

    def test_reading_back_keeps_its_place(self):
        # None: the newest is so far down that the view hasn't made its row
        self.assertNotIn(self.r["upGap"], range(500), "the touchpad scrolled up")
        self.assertNotIn(self.r["wheelGap"], range(50), "the wheel scrolled up")
        self.assertEqual(self.r["halfGap"], 400, "scrolled up within the newest")
        self.assertEqual(self.r["moved"], [], "a new line moved the rows being read")
        self.assertEqual(self.r["grown"], 0, "a reply that grew further down moved them")
        self.assertEqual(self.r["afterPaste"], 0, "a paste written and taken away moved them")

    def test_a_view_made_lower_or_higher_leaves_the_rows_being_read(self):
        self.assertEqual(self.r["cardShown"], 0, "a card under the thread moved the rows being read")
        self.assertEqual(self.r["cardGone"], 0, "a card taken away moved them")
        self.assertEqual(self.r["workingShown"], 0, "the working line and a line with it moved them")
        self.assertEqual(self.r["workingGone"], {"moved": 0, "on": False}, "its end moved them, or took the view down")
        self.assertGreater(self.r["littleGone"], 0, "a card gone took a reader a little way up to the end")
        self.assertEqual(self.r["littleLine"], {"on": False, "ahead": True}, "the next line had it follow again")

    def test_the_round_button_takes_you_to_the_end(self):
        b = self.r["button"]
        self.assertTrue(b["shown"], "the ↓ shows while reading back")
        self.assertFalse(b["on"])
        self.assertNotEqual(b["gap"], 0, "new lines didn't pull the view down")
        c = self.r["clicked"]
        self.assertEqual((c["shown"], c["opacity"], c["gap"], c["on"]), (False, 0, 0, True), "a click: at the end, the ↓ gone")
        self.assertTrue(self.r["upAgain"]["shown"])
        k = self.r["keyed"]
        self.assertEqual((k["shown"], k["gap"], k["on"]), (False, 0, True), "⌘End in the field: at the end")

    def test_back_at_the_end_it_follows_again(self):
        self.assertEqual(self.r["downGap"], 0)
        self.assertEqual(self.r["another"], 0, "another thread opens at its newest")


if __name__ == "__main__":
    unittest.main()
