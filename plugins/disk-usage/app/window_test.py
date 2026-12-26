#!/usr/bin/env python3
"""Disk Usage's whole window (shell.qml) (#4802): ⌘R after a closer look, a place or folder never shown with another's
scan, a scan whose result couldn't be cached, and an Enter held since it opened Clean up. Run in Quickshell offscreen:
the app's files, its shell.qml with a case's steps put in, on a throwaway home. Clean up's helper is a stand-in that
only notes what it was asked, so no trash or cache is ever emptied, and scan.py's can be made slow."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent          # plugins/disk-usage/app
REPO = HERE.parents[2]
END = "        IpcHandler {\n"

# In the window: each step waits for its condition (polled), then acts
STEPS = r'''
        Item {
            id: t
            property var out: ({})
            property var steps: []
            property double since: 0
            property string home: Quickshell.env("HOME")
            function then(cond, act) { steps.push([cond, act]) }
            function wait(ms) { then(() => true, () => { since = Date.now() }); then(() => Date.now() - since > ms, () => {}) }
            function place(name) { return { name: name, path: home + "/" + name, glyph: "folder" } }
            function names() { return win.rows.map(r => r.n) }
            function end() { console.warn("RESULT " + JSON.stringify(out)); Qt.quit() }
            Timer {
                interval: 10; running: true; repeat: true
                // A key pressed by a step (QtTest's) lets the window's events run, this timer's too when it is late: the
                // next step, or the end, came in the middle of this one (#6068)
                property bool busy: false
                onTriggered: {
                    if (busy) return
                    if (!t.steps.length) return t.end()
                    busy = true
                    try { if (t.steps[0][0]()) t.steps.shift()[1]() } finally { busy = false }
                }
            }
            Timer { running: true; interval: 30000; onTriggered: { t.out.stuck = [t.steps.length, win.placePath, t.names(), scanner.error]; t.end() } }
            Component.onCompleted: { %s }
        }
        // QtTest's mouse, for a real button press on the window (its own runs: none, when: false)
        TestCase { id: tc; when: false; name: "window" }
'''

# scan.py with a delay for the commands in SLOW ({"cached NAME": seconds}), and each call noted
SCAN = '''
import json, os, sys, time
name = " ".join([sys.argv[1]] + [os.path.basename(a) for a in sys.argv[2:3]])
with open(os.environ["CALLS"], "a", errors="surrogateescape") as f:
    f.write(name + "\\n")
time.sleep(json.loads(os.environ["SLOW"]).get(name, 0))
args = sys.argv[1:]
if args[0] == "scan" and len(args) == 2:
    args.append("2000000")   # the total to expect: else the disk's, and on a full disk these small files are one "other"
os.execv(sys.executable, [sys.executable, "-B", os.environ["SCAN"]] + args)
'''
CLEAN = '''
import json, os, sys
if sys.argv[1] == "list":
    print(json.dumps([{"id": "trash", "name": "Trash", "glyph": "trash-2", "what": "x", "size": 1000}]))
else:
    with open(os.environ["CALLS"], "a") as f:
        f.write("clean " + " ".join(sys.argv[2:]) + "\\n")
    print(json.dumps({"freed": 1000, "failed": []}))
'''
# gio trash: the path as it came, in bytes, then it goes (into trashed/), or fails as gio does when it isn't there
GIO = '''#!/usr/bin/python3 -I
import os, sys
path = os.fsencode(sys.argv[-1])
with open(os.environ["CALLS"], "ab") as f:
    f.write(b"gio " + path + b"\\n")
try:
    os.rename(path, os.path.join(os.fsencode(os.environ["TRASHED"]), os.path.basename(path)))
except OSError as e:
    sys.exit(f"gio: {e.strerror}")
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "home"
        self.calls = self.tmp / "calls"
        self.calls.touch()
        (self.tmp / "run").mkdir(mode=0o700)
        drop = ("XDG_", "CLAUDE", "WAYLAND", "HYPRLAND")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
        self.env.update(QT_QPA_PLATFORM="offscreen", NO_COLOR="1", HOME=str(self.home), SLOW="{}",
                        XDG_RUNTIME_DIR=str(self.tmp / "run"), CALLS=str(self.calls),
                        SCAN=str(HERE.parent / "lib/scan.py"), TRASHED=str(self.tmp / "trashed"))
        (self.tmp / "trashed").mkdir()
        (self.tmp / "bin").mkdir()
        (self.tmp / "bin/gio").write_text(GIO)
        (self.tmp / "bin/gio").chmod(0o755)
        self.env["PATH"] = f"{self.tmp / 'bin'}:{self.env.get('PATH', '/usr/bin')}"
        for folder in ("One", "Two"):
            (self.home / folder / f"in{folder}").mkdir(parents=True)
            (self.home / folder / f"in{folder}" / "file").write_bytes(os.urandom(2_000_000))

    def play(self, steps, **slow):
        self.env["SLOW"] = json.dumps({k.replace("_", " "): v for k, v in slow.items()})
        app = self.tmp / "plugins/disk-usage/app"
        app.mkdir(parents=True)
        (app.parent / "lib").mkdir()
        (app.parent / "lib/scan.py").write_text(SCAN)
        (app.parent / "lib/clean.py").write_text(CLEAN)
        for f in HERE.iterdir():
            if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
                (app / f.name).symlink_to(f.resolve())
        # AppReload watches the files for a change: none comes here
        head, rest = (HERE / "shell.qml").read_text().replace("    AppReload {}\n", "").split(END)
        (app / "shell.qml").write_text("import QtTest\n" + head + STEPS % steps + END + rest)
        run = subprocess.run(["qs", "-p", str(app)], env=self.env, capture_output=True, text=True, timeout=60)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        out = json.loads(found.group(1))
        self.assertNotIn("stuck", out, run.stdout + run.stderr)
        return out

    def called(self, name):
        return self.calls.read_text().splitlines().count(name)

    def cache(self, folder):
        subprocess.run(["python3", "-B", self.env["SCAN"], "scan", str(self.home / folder), "2000000"], env=self.env,
                       stdout=subprocess.DEVNULL, check=True)

    def test_scan_again_after_a_closer_look(self):
        out = self.play('''
            then(() => win.scan && !scanner.busy, () => win.openPlace(place("One")))
            then(() => win.scan && !scanner.busy, () => {
                const fold = { n: "", k: "o", s: win.here.s, i: 5 }
                win.here.c = [{ n: "inOne", k: "d", s: win.here.s, i: 5, c: [fold] }]
                win.changed(); win.enter(0); out.looking = scanner.graft })
            then(() => !scanner.busy, () => { out.found = names(); win.rescan(); out.again = scanner.busy && !scanner.graft })
            then(() => !scanner.busy, () => {})''')
        self.assertEqual(out, {"looking": True, "found": ["file"], "again": True})
        self.assertEqual((self.called("scan One"), self.called("scan inOne")), (2, 1))

    def test_a_late_cache_never_shows_as_another_place(self):
        """One has a scan, slow to read; Two has none. Two is opened meanwhile and its scan stopped."""
        self.cache("One")
        out = self.play('''
            then(() => win.scan && !scanner.busy, () => { win.openPlace(place("One")); win.openPlace(place("Two")) })
            then(() => scanner.busy, () => { out.path = scanner.path.split("/").pop() })
            wait(1500)
            then(() => true, () => { win.stopScan(); out.rows = names(); out.busy = scanner.busy })
            wait(300)
            then(() => true, () => { out.after = names(); out.error = scanner.error; win.rescan() })
            wait(100)
            then(() => scanner.busy, () => { win.openPlace(place("One")) })
            then(() => win.scan, () => { out.one = names(); out.scan = win.scan.path.split("/").pop() })''',
                        cached_One=1, scan_Two=5)
        self.assertEqual(out, {"path": "Two", "rows": [], "busy": False, "after": [], "error": "",
                               "one": ["inOne"], "scan": "One"})

    def test_a_new_scan_replaces_the_running_one(self):
        out = self.play('''
            then(() => win.scan && !scanner.busy, () => {
                scanner.finished.connect((path, json) => out.got = (out.got || []).concat([path.split("/").pop(), JSON.parse(json).path.split("/").pop()]))
                scanner.scan(home + "/One", false, 2e6); scanner.scan(home + "/Two", false, 2e6) })
            then(() => !scanner.busy, () => {})
            wait(1000)
            then(() => true, () => { out.error = scanner.error })''', scan_One=0.5)
        self.assertEqual(out, {"got": ["Two", "Two"], "error": ""})

    def test_shows_a_scan_that_could_not_be_cached(self):
        (self.home / ".cache/nightdrive").mkdir(parents=True)
        (self.home / ".cache/nightdrive/disk-usage").write_text("no folder can be made here")
        out = self.play('''
            then(() => win.scan && !scanner.busy, () => { scanner.scan(home, false, 4e6) })
            then(() => !scanner.busy, () => { out.rows = names().filter(n => n === "One" || n === "Two").sort(); out.error = scanner.error })''')
        self.assertEqual(out, {"rows": ["One", "Two"], "error": ""})

    def test_a_held_enter_does_not_clean(self):
        out = self.play('''
            then(() => win.scan && cleanPanel.kinds.length, () => {
                win.pane = "side"; win.sideIndex = scanner.places.length + 1; win.sideOpen()
                out.open = cleanPanel.visible
                for (const key of [Qt.Key_Return, Qt.Key_Enter]) cleanPanel.pressed({ key: key, isAutoRepeat: true })
                out.held = cleanPanel.working
                cleanPanel.pressed({ key: Qt.Key_Return, isAutoRepeat: false })
                out.pressed = cleanPanel.working })
            then(() => !cleanPanel.working, () => { out.result = cleanPanel.result })''')
        self.assertEqual(out, {"open": True, "held": False, "pressed": True, "result": "Freed 1.0 kB"})
        self.assertEqual(self.called("clean trash"), 1)

    def test_a_name_that_is_not_utf8(self):
        """A folder and a file named in Latin-1 (an old USB stick, a Windows zip): Qt dropped the byte from a path in
        argv, so a closer look scanned a folder that isn't there and Delete trashed nothing (#4821)"""
        one = os.fsencode(self.home / "One")
        os.mkdir(one + b"/k\xe4yr\xe4")
        with open(one + b"/k\xe4yr\xe4/file", "wb") as f:
            f.write(os.urandom(3_000_000))
        with open(one + b"/k\xe4.txt", "wb") as f:
            f.write(os.urandom(2_500_000))
        out = self.play('''
            then(() => win.scan && !scanner.busy, () => win.openPlace(place("One")))
            then(() => win.scan && !scanner.busy, () => {
                const at = win.rows.findIndex(r => r.k === "d" && r.n.startsWith("k"))
                const r = win.rows[at]
                r.c = [{ n: "", k: "o", s: r.s, i: 5 }]
                win.enter(at); out.looking = scanner.graft })
            then(() => !scanner.busy, () => { out.found = names(); out.error = scanner.error; win.up() })
            then(() => true, () => {
                const at = win.rows.findIndex(r => r.n.endsWith(".txt"))
                out.url = Fmt.fileUrl(win.pathOf(at)).split("/").pop()      // Show in Files' (encodeURIComponent threw)
                win.trashItem(at); confirm.answered(true) })
            then(() => !trashProc.running, () => { out.left = win.rows.filter(r => r.n.startsWith("k")).map(r => r.k); out.failed = toast.danger })''')
        self.assertEqual(out, {"looking": True, "found": ["file"], "error": "", "left": ["d"], "failed": False,
                               "url": "k%E4.txt"})
        self.assertEqual(os.listdir(os.fsencode(self.tmp / "trashed")), [b"k\xe4.txt"])

    def test_mouse_back_and_forward(self):
        """The mouse's back button goes up a folder, forward down again into the one it came from (#4947); a press
        of each, as the window gets it (QtTest), over the list"""
        out = self.play('''
            then(() => win.scan && !scanner.busy, () => win.openPlace(place("One")))
            then(() => win.scan && !scanner.busy, () => {
                win.enter(win.rows.findIndex(r => r.n === "inOne")); out.entered = win.here.n
                const press = b => tc.mouseClick(folder, folder.width / 2, folder.height / 2, b)
                press(Qt.BackButton); out.back = [win.trail.length, win.rows[win.current].n]
                press(Qt.BackButton); out.top = win.trail.length
                press(Qt.ForwardButton); out.forward = win.here.n
                press(Qt.ForwardButton); out.end = win.here.n
                press(Qt.BackButton); win.move(0); win.enter(win.current); win.up()
                press(Qt.LeftButton); out.left = win.trail.length
                cleanPanel.open(); press(Qt.ForwardButton); out.panel = win.trail.length; cleanPanel.close()
                press(Qt.ForwardButton); out.after = win.here.n })''')
        self.assertEqual(out, {"entered": "inOne", "back": [1, "inOne"], "top": 1, "forward": "inOne",
                               "end": "inOne", "left": 1, "panel": 1, "after": "inOne"})

    def test_what_the_keys_do_past_the_shared_list(self):
        """What the kit's test doesn't press (#5697): h goes a folder up first, the sidebar's rows are walked without
        opening them, ⌘C copies the list's path from there too and c doesn't, ⌘R and ⌘B work over Clean up"""
        for n in range(12):
            (self.home / "One" / f"small{n:02}").write_bytes(b"x" * (1_000_000 - n * 10_000))
        (self.tmp / "bin/wl-copy").write_text('#!/bin/sh\necho "copied ${1##*/}" >> "$CALLS"\n')
        (self.tmp / "bin/wl-copy").chmod(0o755)
        out = self.play('''
            const key = (k, m) => tc.keyClick(k, m || Qt.NoModifier)
            then(() => win.scan && !scanner.busy, () => win.openPlace(place("One")))
            then(() => win.scan && !scanner.busy, () => {
                key(Qt.Key_PageDown); out.page = win.current; key(Qt.Key_PageUp); out.back = win.current
                key(Qt.Key_L); out.into = win.here.n; key(Qt.Key_H); out.up = [win.trail.length, win.pane]
                key(Qt.Key_L); key(Qt.Key_Backspace); out.rubbed = [win.trail.length, win.pane]
                key(Qt.Key_Backspace); out.top = win.pane
                key(Qt.Key_H); out.side = win.pane
                key(Qt.Key_End); out.last = win.sideIndex - scanner.places.length; key(Qt.Key_Home)
                out.walked = [win.sideIndex, win.placeName]
                key(Qt.Key_C); key(Qt.Key_Delete); out.asked = confirm.visible
                key(Qt.Key_C, Qt.ControlModifier)
                key(Qt.Key_Escape); out.left = win.pane
                cleanPanel.open(); key(Qt.Key_B, Qt.ControlModifier); out.shown = win.sidebarShown
                key(Qt.Key_Tab); out.tab = win.pane
                key(Qt.Key_R, Qt.ControlModifier); out.again = scanner.busy })
            then(() => !scanner.busy, () => {})
            wait(200)''')
        self.assertEqual(out, {"page": 10, "back": 0, "into": "inOne", "up": [1, "list"], "rubbed": [1, "list"],
                               "top": "list", "side": "side", "last": 1, "walked": [0, "One"], "asked": False,
                               "left": "list", "shown": False, "tab": "list", "again": True})
        self.assertEqual([c for c in self.calls.read_text().splitlines() if c.startswith("copied")], ["copied inOne"])


if __name__ == "__main__":
    unittest.main()
