#!/usr/bin/env python3
"""Claude beside the models follows the window (#5464): `.github/ci/check.py --test plugins/forge/lib/model_chat_follow_test.py`.

app/ModelChat.qml runs in Quickshell offscreen against a stand-in for nightforge's `chat` commands:
- Files talked over, their proposal accepted (it adds them and opens the new print's page), Claude hidden and shown
  again: the conversation is the page's print, not "Pick a model", and a message goes to it.
- Files added stay the conversation until the user moves on, and it then follows.
- An accept that opens the print already picked doesn't swallow the next move: picking another row follows.
- A message written before the pane has opened what the window shows goes to it once it is open.
- A message with nothing to be about isn't lost: it comes back to the field, and a line says why.
- The field's hint names what it is about (#5465): the print, how many marked, a group's name, the files."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
# nightforge's chat commands, each call written down: `chat open` names a print's conversation M-<ids>, files' F
STAND_IN = r"""#!/usr/bin/env python3
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
a = sys.argv[1:]
with open(os.path.join(here, "calls"), "a") as f:
    f.write(" ".join(a) + "\n")
if a[1] == "can":
    out = {"can": True, "why": ""}
elif a[1] == "open":
    rest = [x for x in a[2:] if x != "--json"]
    if rest[0] == "--file":
        out = {"id": "F", "key": "forge:files:F", "kind": "files", "items": [{"n": 1, "name": "clicker"}]}
    else:
        out = {"id": "M-" + "+".join(rest), "key": "forge:models:x", "kind": "models",
               "items": [{"n": i, "name": n} for i, n in enumerate(rest, 1)]}
elif a[2] == "offers":
    out = {"offers": []}
elif a[2] == "accept":
    out = {"open": "fidget", "prints": ["fidget"], "notes": [], "left": []}
elif a[2] == "show":
    out = {"thread": []}
else:
    out = {"queued": False}
print(json.dumps(out))
"""
SHELL = """
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    QtObject {
        id: store
        property var command: ["%(dir)s/stand-in"]
        property string failure: "no answer"
        property var current: null
        property var prints: []
        property var materials: []
        function find(id) { return { id: id } }
        function refresh() {}
    }
    QtObject { id: draft; property string printId: ""; function open(id) { printId = id } }
    QtObject {
        id: app
        property bool pageOpen: false
        function openPrint(id) { store.current = { id: id }; draft.open(id); pageOpen = true }
    }
    QtObject { id: marks; property int count: 0; property var prints: []; function idsOf(p) { return !p ? [] : p.kind === "group" ? p.parts.map(x => x.id) : [p.id] } }
    QtObject { id: toast; property var said: []; function show(text, how) { said = said.concat([text]) } }
    FloatingWindow {
        id: w
        implicitWidth: 500; implicitHeight: 600
        AppLook { id: look }
        ModelChat { id: m; anchors.fill: parent; c: look; app: app; store: store; draft: draft; marks: marks; toast: toast }
        function find(it, test) {
            for (const k of it.children) {
                if (test(k)) return k
                const f = find(k, test)
                if (f) return f
            }
            return null
        }
        // The field's way: what is written goes as the user's Enter sends it
        function write(text) {
            const t = find(m, k => typeof k.submit === "function" && k.draft !== undefined)
            t.draft = text
            t.submit()
        }
        function field() { return find(m, k => typeof k.submit === "function" && k.draft !== undefined).draft }
    }
    Timer {
        property var steps: %(steps)s
        property int i: 0
        running: true; repeat: true; interval: 300
        onTriggered: {
            if (i < steps.length) { interval = Math.max(1, steps[i](m, app, store, w) || 1); i++; return }
            console.warn("RESULT " + JSON.stringify({ subject: m.subject ? m.subject.id : null, title: m.emptyTitle,
                said: toast.said, field: w.field(), hint: m.startHint }))
            Qt.quit()
        }
    }
}
"""


PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ModelChatFollows(unittest.TestCase):
    def run_steps(self, *steps):
        """(the pane in the end, the commands it ran): each step is JavaScript on the pane m, the window app, the store
        and the test window w, and the ms to wait after it."""
        with tempfile.TemporaryDirectory() as tmp:
            for name in os.listdir(APP):
                if name not in ("shell.qml", "kit"):
                    os.symlink(os.path.realpath(os.path.join(APP, name)), os.path.join(tmp, name))
            # The kit, but its big picture preview: a layer over the screen, which offscreen has none of
            kit = os.path.realpath(os.path.join(APP, "kit"))
            os.mkdir(os.path.join(tmp, "kit"))
            for name in os.listdir(kit):
                if name != "AppImagePreview.qml":
                    os.symlink(os.path.join(kit, name), os.path.join(tmp, "kit", name))
            with open(os.path.join(tmp, "kit", "AppImagePreview.qml"), "w", encoding="utf-8") as f:
                f.write(PREVIEW)
            with open(os.path.join(tmp, "stand-in"), "w", encoding="utf-8") as f:
                f.write(STAND_IN)
            os.chmod(os.path.join(tmp, "stand-in"), 0o755)
            code = "[%s]" % ", ".join("(m, app, store, w) => { %s; return %d }" % s for s in steps)
            with open(os.path.join(tmp, "shell.qml"), "w", encoding="utf-8") as f:
                f.write(SHELL % {"dir": tmp, "steps": code})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            r = subprocess.run(["qs", "-p", tmp], env=env, capture_output=True, text=True, timeout=40)
            found = re.search(r"RESULT (\{.*\})", r.stdout + r.stderr)
            self.assertTrue(found, r.stdout + r.stderr)
            with open(os.path.join(tmp, "calls"), encoding="utf-8") as f:
                calls = f.read().splitlines()
            return json.loads(found.group(1)), calls

    @staticmethod
    def said(calls):
        return [c for c in calls if " say " in c]

    def test_the_page_opened_by_an_accept_after_a_hide(self):
        out, calls = self.run_steps(
            ("store.current = { id: 'hook' }", 500),
            ("m.talkAbout(['/tmp/clicker.stl'])", 500),
            ("m.offers.acts.accept({ id: 'o1', kind: 'files' })", 600),
            ("m.visible = false", 400),
            ("m.visible = true", 600),
            ("w.write('Will PLA hold?')", 600))
        self.assertEqual((out["subject"], out["title"]), ("M-fidget", "Talk about fidget"))
        self.assertEqual(self.said(calls), ["chat M-fidget say --json -- Will PLA hold?"])

    def test_files_added_stay_the_conversation_until_the_user_moves_on(self):
        held, _ = self.run_steps(
            ("m.talkAbout(['/tmp/clicker.stl'])", 500),
            ("m.offers.acts.accept({ id: 'o1', kind: 'files' })", 600))
        self.assertEqual(held["subject"], "F")
        moved, _ = self.run_steps(
            ("m.talkAbout(['/tmp/clicker.stl'])", 500),
            ("m.offers.acts.accept({ id: 'o1', kind: 'files' })", 600),
            ("app.pageOpen = false; store.current = { id: 'hook' }", 600))
        self.assertEqual(moved["subject"], "M-hook")

    def test_an_accept_on_the_row_picked_lets_the_next_move_follow(self):
        out, calls = self.run_steps(
            ("store.current = { id: 'fidget' }", 500),
            ("m.offers.acts.accept({ id: 'o1', kind: 'models' })", 600),
            ("app.pageOpen = false; store.current = { id: 'hook' }", 600))
        self.assertEqual(out["subject"], "M-hook")

    def test_written_before_it_opened(self):
        out, calls = self.run_steps(
            ("app.openPrint('fidget')", 1),
            ("w.write('Which way up?')", 800))
        self.assertEqual(out["subject"], "M-fidget")
        self.assertEqual(self.said(calls), ["chat M-fidget say --json -- Which way up?"])

    def test_nothing_to_be_about(self):
        out, calls = self.run_steps(("w.write('Hello?')", 500))
        self.assertEqual((out["subject"], self.said(calls), out["field"]), (None, [], "Hello?"))
        self.assertEqual(len(out["said"]), 1)

    def test_the_hint_names_the_subject(self):
        hints = {}
        for name, step in (("one", "store.current = { id: 'fidget' }"),
                           ("marked", "marks.count = 3; marks.prints = [{ id: 'a' }, { id: 'b' }, { id: 'c' }]; store.current = { id: 'a' }"),
                           ("group", "store.current = { id: 'g', kind: 'group', name: 'Desk set', parts: [{ id: 'a' }, { id: 'b' }] }"),
                           ("files", "m.talkAbout(['/tmp/clicker.stl'])"),
                           ("none", "0")):
            out, _ = self.run_steps((step, 600))
            hints[name] = out["hint"]
        self.assertEqual(hints, {"one": "Ask about fidget", "marked": "Ask about 3 prints", "group": "Ask about Desk set",
                                 "files": "Ask about clicker", "none": "Message Claude…"})


if __name__ == "__main__":
    unittest.main()
