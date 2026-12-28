#!/usr/bin/env python3
"""Ask Claude's robot at the conversation's end (#5555): `.github/ci/check.py --test config/quickshell/askclaude_working_test.py`.

While Claude thinks or runs a tool, its robot (moving by its line's mood, #5556) and a changing line ("Thinking…", AskClaudeThinking.js) are the last
thing in AskClaudeThread, wholly in view. Before, a new request in a long conversation left the view at the last
answer's first line (#3704's stop), with the new request's robot under the card's edge. Once the answer begins, the
robot stays where it is, beside the answer's first line, through the turn's end (#5579): sampled every frame, it is in
one place, and the answer comes a line at a time. The thread runs in Quickshell
offscreen with askclaude_toend_test.py's stub session, the turn played as the session gives it, and the numbers come
back as JSON."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # -I leaves the script's folder out
import askclaude_toend_test as toend  # noqa: E402  the stub session and preview

SESSION = toend.SESSION.replace("    property real turnAt: 0\n", """    property real turnAt: 0
    property bool starting: false
    property string pending: ""
    property var pendingFiles: []
    property var cards: []
""")

SHELL = r'''
import QtQuick
import Quickshell
import "AskClaudeThinking.js" as Thinking
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 400
        AskClaudeThread { id: t; width: parent.width; maxHeight: 400; hint: !t.session.busy }
        property var view: null
        property var working: null
        property var glyph: null
        property var tops: []
        property var out: ({ lines: Thinking.LINES.length, mailLines: Thinking.areaLines("mail"),
            areas: ["mcp__nightdrive__home_assistant_set", "mcp__nightdrive__home_devices", "mcp__nightdrive__forge_print_status",
                    "mcp__nightdrive__mail_search", "mcp__nightdrive__deck_play_album", "mcp__nightdrive__calendar_events",
                    "mcp__nightdrive__notes_read", "WebSearch", "mcp__nightdrive__disk_usage_top",
                    "mcp__nightdrive__bluetooth_connect", "mcp__nightdrive__print_file", "mcp__nightdrive__printers_list",
                    "mcp__nightdrive__deck_control", "mcp__nightdrive__home_assistant_history", "mcp__nightdrive__followup_add",
                    "mcp__nightdrive__web_download", "mcp__nightdrive__notifications_send", "mcp__nightdrive__toString",
                    "mcp__nightdrive__constructor"].map(Thinking.areaOf),
            areaMoods: Object.keys(Thinking.AREA_LINES).reduce((m, a) => m.concat(Thinking.AREA_LINES[a].map(l => l[1])), []),
            aliased: Object.values(Thinking.AREA_ALIASES).concat(Object.values(Thinking.TOOL_AREAS))
                .filter(a => !Thinking.AREA_LINES[a]),
            nextArea: Thinking.next("Thinking…", "mail", () => 0), nextAny: Thinking.next("Thinking…", "mail", () => 0.9),
            nextNone: Thinking.next("Thinking…", "", () => 0),
            moods: ["Dreaming…", "Hmm…", "Licking stamps…", "Warming the nozzle…", "Thinking…"].map(Thinking.moodOf) })
        function find(it) {
            for (const k of it.children) {
                if (!working && k.pop !== undefined && k.typing !== undefined) working = k
                if (!glyph && k.playing !== undefined && k.mood !== undefined && k.parent === working) glyph = k   // the end's, not an answer's
                if (k.rise !== undefined && k.working !== undefined && k.alone !== undefined) tops.push(k)
                if (!view && k.pinned !== undefined && k.glideToEnd !== undefined) view = k
                find(k)
            }
        }
        function words(n) { let s = ""; for (let i = 0; i < n; i++) s += "word" + i % 13 + (i % 9 === 8 ? ".\n\n" : " "); return s }
        // Where the robot's row is in the thread's view: in sight when top >= 0 and bottom <= 0 (from the view's foot)
        function snap() {
            const p = working.mapToItem(t, 0, 0)
            return { shown: working.visible && working.parent.visible, top: Math.round(p.y), bottom: Math.round(p.y + working.height - t.height),
                     line: working.shown, mood: working.mood, playing: glyph.playing, topsWorking: tops.filter(k => k.working).length, pinned: view.pinned, y: Math.round(view.contentY), end: Math.round(view.contentHeight - view.height) }
        }
        // The robots in sight in the last turn, where they are in the view's content (#5579): opacity 0 isn't in sight
        function robots() {
            // Laid out as a frame would be: a Column places its items only before it is drawn, after the timer's turn
            const lay = it => { for (const k of it.children) { lay(k); if (k.forceLayout !== undefined) k.forceLayout() } }
            lay(t)
            const acc = []
            const walk = it => {
                for (const k of it.children) {
                    if (k.playing !== undefined && k.mood !== undefined && k.visible) {
                        let o = 1
                        for (let p = k; p && p !== t; p = p.parent) o *= p.opacity
                        const at = k.mapToItem(view.contentItem, 0, 0)
                        if (o > 0.01 && at.y >= t.lastYouY) acc.push({ x: Math.round(at.x), y: Math.round(at.y) })
                    }
                    walk(k)
                }
            }
            walk(t)
            return acc
        }
        // The live answer's line while none of it is in yet: a visible Text of the answer beside the robot
        function waitingLine() {
            const acc = []
            const walk = it => { for (const k of it.children) {
                if (k.waiting !== undefined && k.reveal !== undefined && k.visible)
                    for (const c of k.children) if (c.text !== undefined && c.font !== undefined && c.visible && c.text === k.waiting) acc.push(c.text)
                walk(k) } }
            walk(t)
            return acc
        }
        function cardRows() {
            const acc = []
            const walk = it => { for (const k of it.children) { if (k.cards !== undefined && k.from !== undefined && k.active) acc.push([k.cards.length, k.visible && k.height > 0]); walk(k) } }
            walk(t)
            return acc
        }
        // Sampled every frame between watch(name) and watch(""): where the robot was each time
        property string watching: ""
        function watch(name) { watching = name; if (name) out[name] = [] }
        Timer {
            running: w.watching !== ""; repeat: true; interval: 16
            onTriggered: w.out[w.watching].push(w.robots())
        }
        // A robot made running: it moves from the start, with no change to set it off
        property var born: null
        Component { id: bornRunning; AskClaudeGlyph { running: true } }
        function add(e) { t.session.entries = t.session.entries.concat([e]) }
        function send(q) { t.session.pending = q; t.session.starting = true; t.session.busy = true }
        property var steps: [
            () => {
                find(t)
                born = bornRunning.createObject(w.contentItem)
                const es = []
                for (let i = 0; i < 6; i++) es.push({ kind: "you", text: "question " + i }, { kind: "text", text: words(120) })
                t.session.entries = es
            },
            () => { out.idle = snap() },
            () => { send("a new question"); out.atSend = snap() },
            () => { out.sent = snap() },
            () => { t.session.starting = false; add({ kind: "you", text: "a new question" }) },
            () => { out.started = snap() },
            () => {}, () => {}, () => {}, () => {}, () => {}, () => {},
            () => add({ kind: "step", id: "m1", name: "mcp__nightdrive__mail_search", text: "Searching mail: Mikko", state: "run" }),
            () => { out.tool = snap() },
            () => {}, () => { out.toolSoon = snap() },
            // The tool runs on: its area's lines after its own (#5556)
            () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {},
            () => { out.toolLater = snap() },
            // Another call with the same text: its own line again
            () => { t.session.entries = t.session.entries.slice(0, -1).concat([{ kind: "step", id: "m2", name: "mcp__nightdrive__mail_search", text: "Searching mail: Mikko", state: "run" }]) },
            () => { out.toolAgain = snap() },
            () => { t.session.entries = t.session.entries.slice(0, -1).concat([{ kind: "step", name: "mcp__nightdrive__mail_search", text: "Searching mail: Mikko", state: "done" }]) },
            // Past a line's 3.5 s with room to spare: at 3.6 s a slow run still had the first line (flaky)
            () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {},
            () => { out.later = snap(); out.laterBot = robots(); watch("afterSteps") },
            // The answer as it streams: a line, half of the next, then the rest
            () => { t.session.live = "The first line.\n\nAnd the sec" },
            () => { out.typing = snap(); out.typingText = t.revealer.html; out.typingBot = robots() },
            () => { t.session.live = words(30) },
            () => { t.session.live = ""; add({ kind: "text", text: words(300) }) },
            () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {}, () => {},
            () => { out.answered = snap(); out.answerTop = Math.round(view.answerTop()); out.answeredBot = robots() },
            () => { t.session.pendingCard = true },
            () => { out.card = snap(); out.cardBot = robots(); watch("") },
            () => { t.session.pendingCard = false; add({ kind: "step", text: "Looking at the home", state: "run" }) },
            () => { out.afterAnswer = snap() },
            // Side by side: the newer one done first, the older one still running
            () => add({ kind: "step", text: "Reading a mail", state: "done" }),
            () => { out.parallel = snap() },
            () => { t.session.busy = false },
            () => { out.done = snap() },
            // Scrolled up to read, then a request sent: the view follows again
            () => { view.contentY = 0 },
            () => { out.readBack = snap() },
            () => send("another"),
            () => { out.sentAgain = snap() },
            // A turn with no steps: the robot from the request to the turn's end, its answer read from above (#5518)
            () => { t.session.starting = false; add({ kind: "you", text: "another" }) },
            () => { out.plainThinking = snap(); out.plainThinkingBot = robots(); watch("plain") },
            // A result card while it works: under the robot, so the answer still begins where the robot is
            () => { t.session.cards = [{ type: "file", title: "notes.txt", path: "/tmp/notes.txt", added: new Date().toISOString() }] },
            () => { out.plainCard = robots(); out.cardShown = cardRows() },
            () => { t.session.live = "One li" },
            () => { out.firstLineWaits = waitingLine() },
            () => { t.session.live = "One line.\n\nTwo li" },
            () => {}, () => { t.session.live = "One line.\n\nTwo lines.\n\n" + words(60) },
            () => {}, () => {},
            () => { const l = t.session.live; t.session.live = ""; add({ kind: "text", text: l }) },
            () => {}, () => { t.session.busy = false },
            () => {}, () => { watch(""); out.plainDone = snap(); out.plainDoneBot = robots() },
            // Read back while an answer comes in: the view stays where you are
            () => { send("a third"); },
            () => { t.session.starting = false; add({ kind: "you", text: "a third" }) },
            () => { view.contentY = 100 },
            () => { t.session.live = words(80) },
            () => {}, () => {},
            () => { out.readingWhileAnswer = { y: Math.round(view.contentY), pinned: view.pinned } },
            () => { const l = t.session.live; t.session.live = ""; add({ kind: "text", text: l }); t.session.busy = false },
            () => {},
            () => { out.readingAfter = { y: Math.round(view.contentY), pinned: view.pinned } },
        ]
        property int at: 0
        Timer {
            running: true; repeat: true; interval: 400
            onTriggered: {
                if (w.at < w.steps.length) { w.steps[w.at++](); return }
                // Only now: a step after it was made, a machine that stood still for 0.2 s had it settling yet (#6182)
                w.out.bornPlaying = w.born.playing
                console.warn("RESULT " + JSON.stringify(w.out))
                running = false
                Qt.quit()
            }
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AskClaudeWorking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            for f in HERE.iterdir():
                if f.name not in ("shell.qml", "AskClaudeSession.qml", "kit") and not f.name.endswith("_test.py"):
                    (app / f.name).symlink_to(f)
            (app / "kit").mkdir()
            for f in (HERE / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit" / "AppImagePreview.qml").write_text(toend.PREVIEW)
            (app / "AskClaudeSession.qml").write_text(SESSION)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=90)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("AskClaudeThread didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def in_sight(self, name):
        s = self.r[name]
        self.assertTrue(s["shown"], (name, s))
        self.assertGreaterEqual(s["top"], 0, (name, s))
        self.assertLessEqual(s["bottom"], 0, ("the robot's row is under the view's edge", name, s))

    def test_hidden_while_idle(self):
        self.assertFalse(self.r["idle"]["shown"])
        self.assertFalse(self.r["done"]["shown"])

    def test_in_sight_from_the_request_on(self):
        # The view stood at the last answer's first line (#3704) before the request: it mustn't stay there
        self.assertLess(self.r["idle"]["y"], self.r["idle"]["end"], "the long conversation's view stops at an answer")
        for name in ("sent", "started", "tool", "later", "afterAnswer"):
            self.in_sight(name)

    def test_lines(self):
        self.assertEqual(self.r["started"]["line"], "Thinking…")
        self.assertEqual(self.r["tool"]["line"], "Searching mail…", "a tool's own line, without its detail")
        self.assertNotIn(self.r["later"]["line"], ("Thinking…", "Searching mail…"), "it changes every few seconds")
        self.assertEqual(self.r["typing"]["line"], "Typing response…")
        self.assertEqual(self.r["afterAnswer"]["line"], "Looking at the home…")

    def test_moods(self):
        # The robot moves by its line (#5556): its tool, its typing, or the line's own mood, played once settled
        self.assertEqual(self.r["started"]["mood"], "look")
        self.assertEqual(self.r["tool"]["mood"], "tool")
        self.assertEqual(self.r["tool"]["playing"], "tool")
        self.assertEqual(self.r["typing"]["mood"], "type")
        self.assertEqual(self.r["moods"], ["sleep", "ponder", "", "sweat", ""])
        self.assertEqual(self.r["done"]["playing"], "", "still once Claude is done")

    def test_a_robot_made_running_moves(self):
        self.assertEqual(self.r["bornPlaying"], "look")

    def test_the_tools_own_line_first(self):
        # Thinking ran its timer before the tool came: the tool's own line still has its whole time, a second call too
        self.assertEqual(self.r["toolSoon"]["line"], "Searching mail…", self.r["toolSoon"])
        self.assertEqual(self.r["toolSoon"]["mood"], "tool")
        self.assertEqual(self.r["toolAgain"]["line"], "Searching mail…", self.r["toolAgain"])

    def test_area_lines(self):
        # A tool of an area with lines of its own: after its own line, the area's, with their moods
        s = self.r["toolLater"]
        self.assertIn(s["line"], self.r["mailLines"], s)
        self.assertNotEqual(s["mood"], "tool", s)
        self.assertEqual(self.r["areas"], ["home_assistant", "home_assistant", "forge", "mail", "deck", "calendar", "notes",
                                           "web", "files", "network", "printers", "printers", "sound", "history",
                                           "remind", "web", "", "", ""])
        # Every area line's mood is one the robot has (#5559), and every alias leads to an area with lines
        self.assertLessEqual(set(self.r["areaMoods"]), {"", "antenna", "ponder", "squint", "sleep", "sweat", "idea"})
        self.assertEqual(self.r["aliased"], [])
        self.assertIn(self.r["nextArea"], self.r["mailLines"])
        self.assertNotIn(self.r["nextAny"], self.r["mailLines"])
        self.assertNotIn(self.r["nextNone"], self.r["mailLines"] + ["Thinking…"])

    def test_typing_reads_the_answer_from_its_start(self):
        # Writing its answer, the view stays at the answer's first line (#3704); the robot is beside it (#5579)
        s = self.r["typing"]
        self.assertFalse(s["shown"], "the end's robot gives way to the answer's")
        self.assertTrue(s["pinned"], s)

    def one_place(self, name, samples):
        # Exactly one robot in the turn at each frame, always at the same place
        self.assertTrue(samples, name)
        for i, bots in enumerate(samples):
            self.assertEqual(len(bots), 1, (name, i, bots, [j for j, b in enumerate(samples) if len(b) != 1][-3:], samples[-1]))
        places = {(b[0]["x"], b[0]["y"]) for b in samples}
        self.assertEqual(len(places), 1, ("the robot moved", name, sorted(places)))
        return places.pop()

    def test_the_robot_stays_put_as_the_answer_comes(self):
        # After steps: from thinking at the end, through the answer coming in, to the card waiting (#5579). It
        # dropped under the coming text and jumped back up to the turn's top once the turn was done
        at = self.one_place("afterSteps", self.r["afterSteps"])
        self.assertEqual([at], [(b["x"], b["y"]) for b in self.r["laterBot"]])
        self.assertEqual([at], [(b["x"], b["y"]) for b in self.r["answeredBot"]])
        # The answer's own robot at the end, beside its first line, and still once the turn is done
        self.assertEqual([at], [(b["x"], b["y"]) for b in self.r["cardBot"]])

    def test_the_robot_stays_put_in_a_turn_with_no_steps(self):
        at = self.one_place("plain", self.r["plain"])
        self.assertEqual([at], [(b["x"], b["y"]) for b in self.r["plainThinkingBot"]])
        self.assertEqual([at], [(b["x"], b["y"]) for b in self.r["plainDoneBot"]])
        self.assertFalse(self.r["plainDone"]["shown"])

    def test_the_view_stays_at_the_answer_while_it_streams(self):
        # review: the live answer's own y (within its row) put the followed view at the conversation's top
        s = self.r["typing"]
        self.assertGreater(s["y"], 0, s)
        bot = self.r["typingBot"][0]["y"]
        self.assertGreaterEqual(bot - s["y"], 0, (bot, s))
        self.assertLess(bot - s["y"], 400, (bot, s))

    def test_a_card_while_it_works(self):
        # The card shows while the turn runs, and the robot doesn't move for it (one_place in the plain turn)
        self.assertEqual(self.r["cardShown"], [[1, True]])
        self.assertEqual(self.r["plainCard"], self.r["plainThinkingBot"])

    def test_the_first_line_being_written_says_so(self):
        self.assertEqual(self.r["firstLineWaits"], ["Typing response…"])

    def test_a_half_written_line_waits(self):
        # Line by line: the first line is in, the second only once it ends
        self.assertIn("first line", self.r["typingText"])
        self.assertNotIn("sec", self.r["typingText"])

    def test_reading_back_while_an_answer_comes_stays(self):
        # #5518: reading above, the answer coming in below doesn't move the view
        self.assertEqual(self.r["readingWhileAnswer"], {"y": 100, "pinned": False})
        self.assertEqual(self.r["readingAfter"], {"y": 100, "pinned": False})

    def test_hidden_until_the_request_rises(self):
        # The robot pops in with the request (#5487), not a moment before under the answer before it
        self.assertFalse(self.r["atSend"]["shown"], self.r["atSend"])

    def test_a_written_answer_holds_the_view_until_the_turn_ends(self):
        # Written and revealed, the turn still running (claude exiting): the view stays at the answer's first line
        s = self.r["answered"]
        self.assertTrue(s["pinned"], s)
        self.assertLess(s["y"], s["end"], s)
        self.assertEqual(s["y"], max(0, self.r["answerTop"] - 4), s)

    def test_a_card_waiting_keeps_the_robot_at_the_turns_top(self):
        s = self.r["card"]
        self.assertFalse(s["shown"], s)
        self.assertEqual(s["topsWorking"], 0, "the turn's own robot shows while its card waits")

    def test_side_by_side_tools(self):
        self.assertEqual(self.r["parallel"]["line"], "Looking at the home…")

    def test_a_request_sent_follows_again(self):
        self.assertFalse(self.r["readBack"]["pinned"])
        s = self.r["sentAgain"]
        self.assertTrue(s["pinned"], s)
        self.in_sight("sentAgain")


if __name__ == "__main__":
    unittest.main()
