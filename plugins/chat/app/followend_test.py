#!/usr/bin/env python3
"""A channel opens exactly at its end (#5674): `.github/ci/check.py --test plugins/chat/app/followend_test.py`.

Rows of long wrapped lines, bursts and links get their full height while the view is put at its end, which left it
short of the end with the ↓ showing; that spot was then kept as the place one was reading, so it came back each time.
ConversationView runs in Quickshell (offscreen) on made-up channels, read to their ends, and goes from one to another
20 times: each must end up at its end with no ↓. A channel scrolled up comes back where it was (#5228), one whose
New line is near its end opens at the end (near its start, at the start), and a line that comes to one at its end keeps
it there. A switch in the middle of a scroll or of the ↓'s glide ends up right too, and a page down moves a page at most."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent

SHELL = r'''
import QtQuick
import Quickshell
import qs
import qs.kit
ShellRoot { FloatingWindow {
    id: win
    implicitWidth: %(w)d; implicitHeight: %(h)d
    AppLook { id: look }
    QtObject {
        id: chat
        property string me: "aurora"
        property bool demo: false
        property int revision: 0
        property var log: ({})
        property var channels: []
        property var conversations: []
        property var card: null
        function messages(id) { return log[id] ? log[id].lines : [] }
        function read(id) { return log[id] ? log[id].read : 0 }
        function marker(id) { return log[id] ? log[id].marker : "" }
        function seen(id) {
            const l = log[id]
            if (!l || l.read === l.lines.length) return
            l.read = l.lines.length
            l.marker = l.lines[l.lines.length - 1].time
            Qt.callLater(() => revision++)
        }
        function people(id) { return [] }
        function named(text, net) { return false }
        function hasOlder(id) { return false }
        function loadingOlder(id) { return false }
        function loadOlder(id) {}
        function meOp(id) { return false }
        function nameOn(net) { return null }
        function nickOn(net) { return { nick: "aurora" } }
        function networkName(net) { return net }
    }
    Store { id: store; chat: chat }
    ConversationView { id: conv; anchors.fill: parent; c: look; store: store; chat: chat }

    function find(item, is) {
        if (is(item)) return item
        for (const k of item.children || []) { const r = find(k, is); if (r) return r }
        return null
    }
    // Made-up lines, the same every run
    property int seed: %(seed)d
    function rnd(n) { seed = (seed * 1103515245 + 12345) %% 2147483648; return Math.floor(seed / 65536) %% n }
    function words(n) {
        const w = "the speaker needs a filter for low notes and every driver tries another harmonic trick before anyone notices it".split(" ")
        const s = []
        for (let i = 0; i < n; i++) s.push(w[rnd(w.length)])
        return s.join(" ")
    }
    function make(n) {
        const out = [], start = Date.now() - 3 * 86400000
        for (let i = 0; i < n; i++) {
            const from = ["mika", "noor", "tess", "ravi"][rnd(4)], burst = 1 + rnd(5)
            for (let b = 0; b < burst; b++)
                out.push({ from: from, kind: "msg", time: new Date(start + i * 2.7 * 86400000 / n + b * 1000).toISOString(),
                           text: rnd(4) === 0 ? "https://example.org/wiki/" + words(2).replace(/ /g, "_") : words(3 + rnd(60)) })
        }
        return out
    }

    property var list: null
    property var ball: null
    property var steps: []
    property int at: -1
    property int tries: 0
    property var out: ({ short: [], opened: 0, places: [], pages: [] })
    property var place: null
    function gap() { return list.originY + list.contentHeight + list.bottomMargin - list.height - list.contentY }
    function there() { return Math.abs(gap()) <= 1 && !ball.shown }
    // The row at the view's top and how far it is past it
    function top() {
        const i = list.indexAt(list.width / 2, list.contentY + 1), row = list.itemAtIndex(i)
        return { i: i, off: row ? list.contentY - row.y : -1 }
    }
    Component.onCompleted: {
        const log = {}, channels = []
        for (const [i, n] of [30, 6, 60, 12, 45].entries()) {
            const id = "net/#c" + i, lines = make(n)
            log[id] = { lines: lines, read: lines.length, marker: lines[lines.length - 1].time }
            channels.push({ id: id, name: "#c" + i, network: "net", networkName: "net", topic: "Topic " + i, people: 3 })
        }
        // Short lines, then a long paste (one row): how far the end is can't be guessed from the rows on screen
        const paste = [], from = Date.now() - 86400000
        for (let i = 0; i < 70; i++) paste.push({ from: i %% 2 ? "mika" : "noor", kind: "msg", time: new Date(from + i * 60000).toISOString(), text: "ok " + i })
        for (let i = 0; i < 80; i++) paste.push({ from: "tess", kind: "msg", time: new Date(from + 80 * 60000 + i * 10).toISOString(), text: "pasted line " + i })
        log["net/#paste"] = { lines: paste, read: paste.length, marker: paste[paste.length - 1].time }
        channels.push({ id: "net/#paste", name: "#paste", network: "net", networkName: "net", topic: "", people: 3 })
        chat.log = log; chat.channels = channels
        const s = []
        for (let i = 0; i < 21; i++) s.push({ name: "switch " + i, act: () => store.pick("net/#c" + (i * 2 + Math.floor(i / 5)) %% 5) })
        // Two lines not read yet: the New line's place in the middle would be past the end
        s.push({ name: "away", act: () => store.pick("net/#c0") })
        s.push({ name: "new line", act: () => { const l = chat.log["net/#c2"]; l.read = l.lines.length - 1; l.marker = l.lines[l.read - 1].time; store.pick("net/#c2") } })
        s.push({ name: "line came", act: () => { chat.log["net/#c2"].lines.push({ from: "uma", kind: "msg", time: new Date().toISOString(), text: words(70) }); chat.revision++ } })
        s.push({ name: "scrolled up", up: true, act: () => conv.scroll(-1.5) })
        s.push({ name: "away again", act: () => store.pick("net/#c0") })
        s.push({ name: "back", back: true, act: () => store.pick("net/#c2") })
        s.push({ name: "End", act: () => conv.toLatest() })
        // All but its first lines not read yet: the New line's place in the middle would be above the first line
        s.push({ name: "new line at the top", early: true, act: () => { const l = chat.log["net/#c4"]; l.read = 1; l.marker = l.lines[0].time; store.pick("net/#c4") } })
        // A switch while the view still moves (a wheel's scroll): the end is followed as the pane gets narrower
        for (const id of ["net/#c1", "net/#c3", "net/#c0"]) {
            s.push({ name: "flick", wait: 1, act: () => list.flick(0, 2500) })
            s.push({ name: "switched in a flick", act: () => store.pick(id) })
            s.push({ name: "narrower", act: () => { conv.anchors.rightMargin = conv.anchors.rightMargin ? 0 : 200 } })
        }
        s.push({ name: "wide again", act: () => { conv.anchors.rightMargin = 0 } })
        // A switch while the ↓ glides: the other one's place stays
        s.push({ name: "to c2", act: () => { store.pick("net/#c2"); conv.toLatest() } })
        s.push({ name: "scrolled up", up: true, act: () => conv.scroll(-1.5) })
        s.push({ name: "to c0", act: () => store.pick("net/#c0") })
        s.push({ name: "up in it", wait: 2, act: () => conv.scroll(-3) })
        s.push({ name: "back in a glide", back: true, act: () => { conv.toLatest(); store.pick("net/#c2") } })
        // Pages down from a few starts near the top
        s.push({ name: "to paste", act: () => store.pick("net/#paste") })
        for (const off of [0, 150, 300, 450]) {
            s.push({ name: "to the top", wait: 2, act: () => { conv.scroll(-50); conv.scroll(-50) } })
            s.push({ name: "from " + off, wait: 1, act: () => conv.scroll(off / (list.height * 0.85)) })
            for (let i = 0; i < 9; i++) s.push({ name: "page", wait: 1, act: () => {
                const y = list.contentY
                conv.scroll(1)
                out.pages.push((list.contentY - y) / (list.height * 0.85))
            } })
        }
        steps = s
        store.pick("net/#c4")
        tick.start()
    }
    function next() {
        at++; tries = 0
        if (at >= steps.length) { console.warn("RESULT " + JSON.stringify(out)); Qt.quit(); return }
        steps[at].act()
    }
    // Each step has a second and a half to come to its end, and must still be there a turn later
    property bool held: false
    Timer {
        id: tick
        interval: 60; repeat: true
        onTriggered: {
            if (win.at < 0) {
                win.list = win.find(conv, k => !!k.positionViewAtEnd && k.count > 5)
                win.ball = win.find(conv, k => k.follow !== undefined && k.shown !== undefined)
                if (win.list && win.ball) win.next()
                return
            }
            const s = win.steps[win.at]
            if (s.wait) { if (++win.tries >= s.wait) win.next(); return }
            if (s.up || s.back || s.early) {
                if (++win.tries < 6) return
                if (s.early) { win.out.above = win.list.originY - win.list.topMargin - win.list.contentY; win.next(); return }
                if (s.up) win.place = win.top()
                else win.out.places.push([win.place, win.top(), win.ball.shown])
                win.next()
                return
            }
            const ok = win.there()
            if (ok && win.held) { win.out.opened++; win.held = false; win.next(); return }
            win.held = ok
            if (++win.tries > 25) { win.out.short.push(s.name + ": " + win.gap().toFixed(1)); win.held = false; win.next() }
        }
    }
} }
'''

# Window sizes, a scale and the lines' seed: each run has other heights
RUNS = [(985, 854, "1", 7), (985, 1000, "2", 21), (700, 700, "1.25", 33)]


def run(w, h, scale, seed, shell=SHELL):
    source = shell
    with tempfile.TemporaryDirectory() as tmp:
        shell, run_dir = Path(tmp) / "shell", Path(tmp) / "run"
        shell.mkdir()
        run_dir.mkdir(mode=0o700)
        for f in HERE.iterdir():
            if f.name != "shell.qml" and not f.name.endswith(".py"):
                (shell / f.name).symlink_to(f)
        (shell / "shell.qml").write_text(source % {"w": w, "h": h, "seed": seed})
        env = dict(os.environ, HOME=tmp, CHAT_HOME=tmp + "/chat", XDG_CACHE_HOME=tmp + "/cache", XDG_DATA_HOME=tmp + "/data",
                   XDG_RUNTIME_DIR=str(run_dir), QT_QPA_PLATFORM="offscreen", QT_QPA_PLATFORMTHEME="",
                   QT_SCALE_FACTOR=scale, NO_COLOR="1")
        got = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=90)
    found = re.search(r"RESULT (\{.*\})", got.stdout + got.stderr)
    if not found:
        raise AssertionError("no result from qs:\n" + got.stdout + got.stderr)
    return json.loads(found.group(1))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class OpensAtItsEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(len(RUNS)) as pool:
            cls.results = list(pool.map(lambda r: run(*r), RUNS))

    def test_at_the_end_every_time(self):
        for size, out in zip(RUNS, self.results):
            with self.subTest(size=size):
                self.assertEqual(out["short"], [], "left short of the end (px)")
                self.assertEqual(out["opened"], 36)

    def test_scrolled_up_comes_back_there(self):
        for size, out in zip(RUNS, self.results):
            with self.subTest(size=size):
                self.assertEqual(len(out["places"]), 2)      # a plain switch, and one while the ↓ glided
                for before, after, ball in out["places"]:
                    self.assertTrue(ball, "no ↓ on a channel scrolled up")
                    self.assertGreaterEqual(before["off"], 0)
                    self.assertEqual(before["i"], after["i"])
                    self.assertAlmostEqual(before["off"], after["off"], delta=1.5)

    def test_a_new_line_near_the_top_leaves_no_room_above(self):
        for size, out in zip(RUNS, self.results):
            with self.subTest(size=size):
                self.assertLessEqual(out["above"], 1, "px of nothing above the first line")

    def test_a_page_down_moves_a_page_at_most(self):
        for size, out in zip(RUNS, self.results):
            with self.subTest(size=size):
                self.assertEqual(len(out["pages"]), 36)
                self.assertLessEqual(max(out["pages"]), 1.02, "pages moved by one PageDown")


if __name__ == "__main__":
    unittest.main()
