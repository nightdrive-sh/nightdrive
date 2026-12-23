#!/usr/bin/env python3
"""A picture pasted or dropped into an app's own Claude (#5810): `.github/ci/check.py --test
config/quickshell/kit/claudepicture_test.py`.

ClaudeChat runs in Quickshell offscreen over Home's own command (`nighthome chat`), given only its `canArgs` as Home and
the other apps give it: ⌘V of a screenshot puts its thumbnail under the field, a dropped picture joins it, × takes one
back and deletes it, and what is sent names the one left. The clipboard is a fake wl-paste, and `say` is only written
down (plugins/tasks/lib/chat_files_test.py has the turn, and message_pictures_test.py what Claude is given).
CLAUDE_PICTURE_SHOT=FILE saves the pane's picture with both thumbnails."""

import base64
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
HOME = HERE.parents[2] / "plugins/home/bin/nighthome"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==")

WL_PASTE = """#!/bin/sh
if [ "$1" = --list-types ]; then echo image/png; exit 0; fi
cat "$CLIP"
"""
# Home's command, but for say: its words go to a file
COMMAND = """#!/bin/sh
if [ "$1 $2" = "chat say" ]; then for a; do last=$a; done; printf %s "$last" > "$SAID"; echo '{"queued": false}'; exit 0; fi
exec "$NIGHTHOME" "$@"
"""

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 460; implicitHeight: 700
        AppLook { id: look }
        Rectangle {
            id: root; anchors.fill: parent; color: look.solid
            ClaudeChat {
                id: pane; anchors.fill: parent; c: look
                command: [Quickshell.env("COMMAND")]
                canArgs: ["chat", "can"]; chat: can ? ["chat"] : []; where: "pages"
                toast: QtObject { function show(t) { tc.out.toast = t } }
            }
            // A file manager's drag, as plugins/tasks/lib/page_drop_test.py's
            Item {
                id: carrier; width: 2; height: 2; z: 1000
                property var dropUrls: [Quickshell.env("DROP_URL")]
                Drag.keys: ["text/uri-list"]; Drag.hotSpot: Qt.point(1, 1)
            }
        }
        Timer { running: true; interval: 100; onTriggered: tc.go() }
        TestCase {
            id: tc; when: false; name: "picture"; parent: root
            property var out: ({})
            function until(f) { for (let i = 0; i < 400 && !f(); i++) wait(30); return !!f() }
            function find(item, test) {
                if (test(item)) return item
                for (const ch of item.children) { const f = find(ch, test); if (f) return f }
                return null
            }
            function go() {
                try { run() } catch (e) { out.error = String(e) + " " + e.stack }
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
            function run() {
                out.can = until(() => pane.can && pane.readFor !== "")
                const pastes = find(pane, i => i.files !== undefined && typeof i.discard === "function")
                pastes.paste(null)                                  // what the field's ⌘V runs (isPaste)
                out.pasted = until(() => pastes.files.length === 1)
                carrier.x = pane.width / 2; carrier.y = 200
                carrier.Drag.active = true
                carrier.x += 3; wait(100)
                carrier.Drag.drop(); carrier.Drag.active = false
                out.dropped = until(() => pastes.files.length === 2)
                out.files = pastes.files.slice()
                wait(300)
                const shot = Quickshell.env("CLAUDE_PICTURE_SHOT")
                if (shot) { let saved = false; root.grabToImage(r => { r.saveToFile(shot); saved = true }); until(() => saved) }
                pastes.remove(1)
                out.left = pastes.files.length
                wait(1500)
                find(pane, i => typeof i.takeFiles === "function" && i.pasteWhere !== undefined).send(pastes.message("What is this?"))
                wait(1500)
            }
        }
    }
}
'''
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ClaudePicture(unittest.TestCase):
    def test_a_picture_goes_with_the_message(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app = Path(tmp.name).resolve()
        (app / "kit").mkdir()
        for f in HERE.iterdir():
            if f.name != "AppImagePreview.qml":
                (app / "kit" / f.name).symlink_to(f)
        (app / "kit" / "AppImagePreview.qml").write_text(PREVIEW)     # a layer over the screen: offscreen has none
        for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "ClipCopy.qml", "Spin.qml"):
            (app / name).symlink_to(QUICKSHELL / name)
        (app / "shell.qml").write_text(SHELL)
        (app / "bin").mkdir()
        for name, text in (("wl-paste", WL_PASTE), ("home-chat", COMMAND), ("claude", "#!/bin/sh\n")):
            (app / "bin" / name).write_text(text)
            (app / "bin" / name).chmod(0o755)
        clip, dropped, said = app / "clip.png", app / "dropped shot.png", app / "said"
        # A made-up one may be given for the picture (CLAUDE_PICTURE_SHOT)
        given = os.environ.get("CLAUDE_PICTURE")
        for f in (clip, dropped):
            f.write_bytes(Path(given).read_bytes() if given else PNG)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "DBUS_"))}
        env.update(QT_QPA_PLATFORM="offscreen", NO_COLOR="1", HOME=str(app / "home"), PATH=f"{app}/bin:{os.environ['PATH']}",
                   XDG_RUNTIME_DIR=str(app / "run"), NIGHTDRIVE_CLAUDE=str(app / "bin/claude"), NIGHTHOME=str(HOME),
                   COMMAND=str(app / "bin/home-chat"), CLIP=str(clip), SAID=str(said), DROP_URL=dropped.as_uri())
        (app / "home").mkdir()
        (app / "run").mkdir(mode=0o700)
        run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=120)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertTrue(found, log[-4000:])
        out = json.loads(found.group(1))
        self.assertEqual({k: out.get(k) for k in ("can", "pasted", "dropped", "left", "error", "toast")},
                         {"can": True, "pasted": True, "dropped": True, "left": 1, "error": None, "toast": None}, log[-2000:])
        kept = app / "home/.local/state/nightdrive/tasks/pasted/chat-home"
        first, second = (Path(f["path"]) for f in out["files"])
        self.assertEqual((first.parent, second.parent, second.name), (kept, kept, dropped.name))
        self.assertTrue(first.exists())
        self.assertFalse(second.exists(), "× deletes the one taken back")
        self.assertTrue(dropped.exists(), "and only the copy")
        self.assertEqual(said.read_text(), f"What is this?\n\n[Image: {first}]")


if __name__ == "__main__":
    unittest.main()
