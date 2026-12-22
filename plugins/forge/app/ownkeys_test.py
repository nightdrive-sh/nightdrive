#!/usr/bin/env python3
"""Forge's own keys, and what its shared ones ask of nightforge (#5699), beside appkeys_test.py. nightforge is a stand-in
that lists made-up prints with the real one, writes down what else it is asked and answers for the printer, so nothing
reaches one. APPKEYS_ROOT: another checkout's app."""
import json
import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402

HERE = Path(os.environ.get("APPKEYS_ROOT") or ROOT)
STORE = "plugins/forge/app/Store.qml"
STUB = """#!/bin/sh
REAL="%s/plugins/forge/bin/nightforge"
case $1 in
    status) cat "$HOME/status.json"; exit ;;
    list|history|materials|templates) exec "$REAL" "$@" ;;
    # The library's row with a model to draw: the real one would slice it
    show|slice) "$REAL" list --json | python3 -c 'import json, sys
print(json.dumps({**next(p for p in json.load(sys.stdin) if p["id"] == sys.argv[1]), "mesh": "/made-up.glb",
                  **({"copies": int(sys.argv[sys.argv.index("--copies") + 1])} if "--copies" in sys.argv else {})}))' "$2" "$@"; exit ;;
esac
echo "$*" >> "$HOME/calls"
echo '{"name": "it", "trashed": "it.1", "now": "on", "was": {}}'
""" % HERE
# The bed without its 3D, which needs a graphics card: offscreen it shows a picture, and nothing goes full screen
BED = """import QtQuick
Item { property var c; property string mesh; property var size; property var layout; property bool steady; property bool bare
    property bool failed: false; property real reach: 50
    function reset() {} function fly(f, s, u) {} function turn(y, p) {} }
"""
CUBE = "solid a\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 10 0 0\nvertex 0 10 10\nendloop\nendfacet\nendsolid a\n"
IDLE = {"state": "idle", "busy": False, "printer": "Made up"}
PRINTING = {"state": "printing", "busy": True, "printer": "Made up", "name": "Print 0", "progress": 40, "project": "none",
            "guard": {"on": False, "looks": 0, "tokens": 0}}
WAITING = {**IDLE, "waiting": {"id": "x", "name": "Later", "start": 1900000000, "ready": 1900003600}}
ASKS = ("trash", "group", "ungroup", "print", "pause", "stop", "guard", "cancel")


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    def open(self, status=IDLE):
        """The library: Print 4, Print 3, Case (2 and 1) and Print 0."""
        def fill(home, env):
            for k in [k for k in env if k.startswith("FORGE_")]:
                del env[k]
            env["FORGE_LIBRARY"] = str(home / "Prints")
            (home / "status.json").write_text(json.dumps(status))
            for i in range(5):
                folder = home / "Prints" / ("print-%d" % i)
                folder.mkdir(parents=True)
                (folder / "a.stl").write_text(CUBE)
                (folder / "project.json").write_text(json.dumps({
                    "name": "Print %d" % i, "added": 1760000000 + i, "sha256": "0", "model": "a.stl", "models": ["a.stl"], "material": "pla",
                    "copies": 1, "max_copies": 4, "size": [10, 10, 10], "settings": {}, "changes": [],
                    "slice": {"seconds": 600, "grams": 5, "layers": 50, "warnings": []}, **({"group": "Case"} if i in (1, 2) else {})}))
                (folder / "history.jsonl").write_text(json.dumps({
                    "at": 1760000000 + i * 1000, "material": "pla", "copies": 1, "seconds": 600, "result": "done", "rating": "yes"}) + "\n")

        store, path = (HERE / STORE).read_text(), 'Quickshell.shellDir + "/../bin/nightforge"'
        self.assertIn(path, store)
        self.app = appkeys.App("plugins/forge/app", fill, stubs={"nightforge": STUB}, root=HERE, stand_ins={
            "plugins/forge/app/ModelView.qml": BED,
            STORE: store.replace(path, 'Quickshell.env("HOME") + "/.local/bin/nightforge"')})
        self.addCleanup(self.app.close)
        self.leave_watch()
        self.app.until(lambda s: len(s["rows"]) == 4 and any("Made up" in t for t in s["texts"]))

    def leave_watch(self):
        """The app's reload watch stays as long as the window: not waited for (4 s a window)."""
        end = time.monotonic() + 3
        while time.monotonic() < end:
            for pid in self.app.busy():
                try:
                    if b"reload_watch.py" in Path("/proc", pid, "cmdline").read_bytes():
                        self.app.steady.add(pid)
                        return
                except OSError:
                    pass
            time.sleep(0.02)

    def asked(self, *keys):
        """What the keys asked of nightforge, without its reads."""
        calls = self.app.home / "calls"
        calls.unlink(missing_ok=True)
        self.app.press(*keys)
        lines = calls.read_text().splitlines() if calls.exists() else []
        return [x.replace(" --json", "") for x in lines if x.split()[0] in ASKS]

    def says(self, text):
        return any(text in t for t in self.app.state()["texts"])

    def test_print(self):
        self.open()
        for there, key in (([], "p"), (["o"], "Return"), (["h", "3"], "p")):
            self.app.press(*there)
            if "3" in there:
                self.app.until(lambda s: len(s["rows"]) == 5)       # History is read as it opens
            self.assertEqual(self.app.press(key)["panels"], ["ReadyPanel"], there)
            self.assertEqual(self.app.press("Escape")["panels"], [])
        # A group's row isn't printed; ⏎ and l open it, h goes back to its row
        self.app.press("1", "g", "g", "j", "j", "p")
        self.assertTrue(self.says("Open Case for its prints"))
        self.assertEqual(len(self.app.press("l")["rows"]), 2)
        self.assertEqual([r["selected"] for r in self.app.press("h")["rows"]], [False, False, True, False])

    def test_trash(self):
        self.open()
        self.assertEqual(self.asked("d"), ["trash print-4"])
        self.open()
        self.assertEqual(self.asked("s", "s", "meta+BackSpace"), ["trash print-4", "trash print-3"])
        self.open()
        self.assertEqual(self.asked("j", "j", "ctrl+BackSpace", "d"), [])       # a group's row
        self.assertEqual(self.asked("Tab", "d", "ctrl+BackSpace"), [])          # nor from the sidebar

    def test_full_screen(self):
        # The model alone over the page: no key there is about the print under it
        self.open()
        self.app.press("l")
        self.app.until(lambda s: "Preview" in self.app.press("f")["focus"])     # once the model is there
        self.assertIn("Preview", self.app.state()["focus"])
        self.assertEqual(self.asked("d", "s", "a", "ctrl+BackSpace", "meta+BackSpace", "ctrl+x", "ctrl+g"), [])
        self.assertIn("Preview", self.app.state()["focus"])
        self.assertNotIn("Preview", self.app.press("Escape")["focus"])

    def test_groups(self):
        self.open()
        self.assertEqual(self.app.press("s", "s", "ctrl+g")["panels"], ["AppPrompt"])
        self.app.press("Escape", "Escape")
        self.assertEqual(self.asked("g", "g", "j", "j", "ctrl+shift+g"), ["ungroup -- Case"])
        self.open()
        self.assertEqual(self.app.press("/", "ctrl+g")["panels"], ["AppPrompt"])    # from the search too
        self.app.press("Escape")
        self.assertEqual(self.asked("g", "g", "x", "j", "j", "l", "v"), ["group --id -- Case print-4"])

    def test_from_a_field(self):
        # Tab from the search closes the key sheet over it, and the sidebar has the keys
        self.open()
        self.assertTrue(self.app.press("/", "ctrl+?")["sheet"])
        s = self.app.press("Tab")
        self.assertEqual((s["sheet"], s["field"], s["nav"][0]["active"]), (False, False, True))

    def test_page(self):
        self.open()
        copies = lambda: next(t for t in self.app.press("l", "h", "l")["texts"] if t in "1234")
        self.assertEqual(copies(), "1")
        self.assertIn("3", self.app.press("+", "=")["texts"])
        self.assertIn("2", self.app.press("-")["texts"])
        self.assertTrue(any(n["selected"] and n["label"] == "History" for n in self.app.press("shift+h")["nav"]))

    def test_printing(self):
        self.open(PRINTING)
        self.assertEqual(self.asked("4", "Space"), ["pause"])
        self.assertEqual(self.asked("w"), ["guard on"])
        self.assertEqual(self.app.press("shift+s")["panels"], ["AppConfirm"])
        self.assertEqual(self.asked("Return"), ["stop"])
        self.assertEqual(self.asked("Tab", "Space", "w", "shift+s"), [])        # the sidebar has the keys

    def test_waiting(self):
        self.open(WAITING)
        self.assertEqual(self.asked("shift+s"), ["cancel"])
        self.assertEqual(self.asked("Tab", "shift+s"), ["cancel"])


if __name__ == "__main__":
    unittest.main()
