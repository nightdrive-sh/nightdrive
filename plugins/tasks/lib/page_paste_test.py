#!/usr/bin/env python3
"""⌘V on a task's page attaches the clipboard's pictures and files to the task (#5570): `.github/ci/check.py --test
plugins/tasks/lib/page_paste_test.py`.

⌘V did nothing on the page: only Claude's field took a picture. Now, on the page and in its note alike, a screenshot
(image/png) or the pictures copied in Files (x-special/gnome-copied-files, or another file manager's text/uri-list)
become the task's attachments; in the note nothing goes into the text, and text is pasted as before. The whole window
(app/shell.qml) runs in Quickshell offscreen over the real lib/cli.py, the clipboard a fake wl-paste on PATH whose
content the driver picks ($CLIP_DIR/now), and Qt's own clipboard for the text the note pastes. ⌘V comes as Hyprland
sends it, ⇧Insert, and as Ctrl+V. PAGE_PASTE_SHOTS=DIR saves the page's picture after the pastes."""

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
sys.path.insert(0, str(HERE))
from window_run import window  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64

# A clipboard: $CLIP_DIR/now names the case; the case's types are its folder's files (type with / as _)
FAKE = """#!/bin/sh
d="$CLIP_DIR/$(cat "$CLIP_DIR/now")"
if [ "$1" = --list-types ]; then ls "$d" | sed 's|_|/|'; exit 0; fi
for a; do t=$a; done
cat "$d/$(printf %s "$t" | tr / _)"
"""

DRIVER = r"""
    Process { id: picker }
    TextEdit { id: clipText }
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "pagepaste"; parent: keyRoot
        property var out: ({})
        readonly property string shots: Quickshell.env("PAGE_PASTE_SHOTS") || ""
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function find(item, test) {
            if (test(item)) return item
            for (const ch of item.children) { const f = find(ch, test); if (f) return f }
            return null
        }
        function attachments() {
            return find(taskPage, i => typeof i.attach === "function" && typeof i.detach === "function")
        }
        function note() { return find(taskPage, i => typeof i.keepAside === "function" && i.editor !== undefined) }
        // The clipboard's content for the next paste: wl-paste's case, and Qt's text for the note's own paste
        function clipboard(name, text) {
            picker.exec(["sh", "-c", 'printf %s "$1" > "$CLIP_DIR/now"', "sh", name])
            until(() => !picker.running)
            clipText.text = text; clipText.selectAll(); clipText.copy()
        }
        // name's clipboard pasted with key (as Hyprland's ⌘V, ⇧Insert, or Ctrl+V): what came of it
        function paste(tag, name, ctrl) {
            clipboard(name, "words from the clipboard")
            const a = attachments(), before = a.files.length, text = note().text
            if (ctrl) keyClick(Qt.Key_V, Qt.ControlModifier)
            else keyClick(Qt.Key_Insert, Qt.ShiftModifier)
            // Text on the page brings nothing: its command's end is what there is to wait for
            let ran = false
            until(() => {
                const busy = attachments().busy
                ran = ran || busy
                return attachments().files.length > before || note().text !== text || tag === "pageText" && ran && !busy
            })
            wait(400)                   // nothing more comes: no text after a picture, no attachment after text
            out[tag] = { attached: attachments().files.length - before,
                         names: attachments().files.map(f => f.name).sort(),
                         noteAdded: note().text.replace(text, "") }
        }
        function go() {
            try { run() } catch (e) { out.error = String(e) + " " + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function run() {
            until(() => win.whole && win.tasks.length > 0)
            keyRoot.anchors.fill = undefined
            keyRoot.width = 1400; keyRoot.height = 900
            win.openNumber(1)
            until(() => taskPage.made().task.number === 1)
            wait(500)
            keyRoot.forceActiveFocus()
            paste("pageShot", "shot", false)
            paste("pageFiles", "files", true)
            paste("pageText", "text", false)
            // In the note, the keys in its text
            note().write()
            until(() => note().focused)
            out.noteFocused = note().focused
            paste("noteShot", "shot", false)
            paste("noteUris", "uris", true)
            paste("noteText", "text", false)
            if (shots) {
                let saved = false
                keyRoot.grabToImage(r => { r.saveToFile(shots + "/page.png"); saved = true })
                until(() => saved)
            }
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class PagePaste(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, (HERE / "cli.py").read_text(), "import QtTest\nimport Quickshell.Io\n")
            bin_, clip, pics = tmp / "bin", tmp / "clip", tmp / "pictures"
            for d in (bin_, pics):
                d.mkdir()
            (bin_ / "wl-paste").write_text(FAKE)
            (bin_ / "wl-paste").chmod(0o755)
            shots = [pics / f"copied {i}.png" for i in range(3)]
            for s in shots:
                s.write_bytes(PNG)
            (pics / "other.png").write_bytes(PNG)
            uris = [s.as_uri() for s in shots]
            cases = {
                "shot": {"image/png": PNG, "text/plain": "ignored"},
                # Files and Nautilus: their own type, its first line copy, beside the uri-list and the paths as text
                "files": {"x-special/gnome-copied-files": "copy\n" + "\n".join(uris),
                          "text/uri-list": "\r\n".join(uris) + "\r\n", "text/plain": "\n".join(map(str, shots))},
                # Another file manager's: the uri-list only
                "uris": {"text/uri-list": (pics / "other.png").as_uri() + "\r\n"},
                "text": {"text/plain": "words from the clipboard"},
            }
            for name, types in cases.items():
                (clip / name).mkdir(parents=True)
                for t, content in types.items():
                    (clip / name / t.replace("/", "_")).write_bytes(content if isinstance(content, bytes) else content.encode())
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), CLIP_DIR=str(clip),
                       PATH=f"{bin_}:{os.environ.get('PATH', '/usr/bin:/bin')}")
            r = subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--json", "--list", "Main",
                                "A task to paste into"], env=env, capture_output=True, text=True, check=True)
            assert json.loads(r.stdout)["id"]
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))
        assert "error" not in cls.r, (cls.r, cls.log[-2000:])

    def got(self, tag):
        return self.r.get(tag) or {}

    def test_a_screenshot_on_the_page_is_attached(self):
        got = self.got("pageShot")
        self.assertEqual(got.get("attached"), 1, self.r)
        self.assertTrue(any(n.startswith("pasted-") and n.endswith(".png") for n in got["names"]), got)

    def test_three_pictures_copied_in_files_are_attached(self):
        got = self.got("pageFiles")
        self.assertEqual(got.get("attached"), 3, self.r)
        self.assertTrue({"copied 0.png", "copied 1.png", "copied 2.png"} <= set(got["names"]), got)

    def test_text_on_the_page_attaches_nothing(self):
        self.assertEqual(self.got("pageText").get("attached"), 0, self.r)

    def test_in_the_note_a_picture_is_attached_and_the_text_left_alone(self):
        self.assertTrue(self.r.get("noteFocused"), self.r)
        for tag in ("noteShot", "noteUris"):
            got = self.got(tag)
            self.assertEqual(got.get("attached"), 1, (tag, self.r))
            self.assertEqual(got.get("noteAdded"), "", (tag, got))
        self.assertIn("other.png", self.got("noteUris")["names"])

    def test_in_the_note_text_is_pasted_as_before(self):
        got = self.got("noteText")
        self.assertEqual(got.get("attached"), 0, self.r)
        self.assertEqual(got.get("noteAdded"), "words from the clipboard", got)


if __name__ == "__main__":
    unittest.main()
