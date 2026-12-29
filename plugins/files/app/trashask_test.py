#!/usr/bin/env python3
"""Whether moving to the trash asks first (#6261): `.github/ci/check.py --test plugins/files/app/trashask_test.py`. Each
choice of the settings' "Ask before moving to the trash" with d, ⌘⌫, the menu's row and a drop on Trash, on a made-up
file and on a folder of the sidebar's, in Files' window offscreen; and the choice made with the keys, kept in
settings.json for the next start. The files go to the throwaway home's own trash."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/files/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

APP = "plugins/files/app"
WINDOW = APP + "/FilesWindow.qml"
PROBE = """
    IpcHandler {
        target: "probe"
        function pick(name: string): string {
            if (win.path !== win.home + "/Work" || !win.fresh || win.loading || win.pickedByProbe(name) < 0) return "wait"
            win.toList(); win.marks = ({}); win.current = win.pickedByProbe(name)
            return "ok"
        }
        function drop(url: string): void { win.acts.dropped({ urls: [url], accept: () => {} }, "", true) }
        function picker(on: bool): void { win.pickRequest = on ? { title: "Open", mode: "open" } : null }
        function known(on: bool): void { places.known = on }
        function asks(): string { return win.settings.trashAsk }
    }
    function pickedByProbe(name) { return win.rows.findIndex(r => r.name === name) }
    AppTestKeys {}"""
WAYS = ("d", "chord", "menu", "drop")
ASKS = {"always": WAYS, "keys": ("d", "menu", "drop"), "never": ()}


def fill(home, env):
    appkeys_test.Files.fill(home, env)
    for choice in ASKS:
        for way in WAYS:
            (home / "Work" / f"{choice}-{way}.txt").write_text("Made up\n")
    (home / "Work" / "Kept").mkdir()
    (home / "Work" / "Slashed").mkdir()
    places = json.loads((home / "places.json").read_text())
    places["bookmarks"] = [{"name": "Kept", "path": str(home / "Work/Kept"), "glyph": "folder", "missing": False},
                           {"name": "Slashed", "path": str(home / "Work/Slashed") + "/", "glyph": "folder", "missing": False}]
    (home / "places.json").write_text(json.dumps(places))


def question(s):
    return next((t for t in s["texts"] if t.startswith("Move “")), "")


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class TrashAsk(unittest.TestCase):
    def setUp(self):
        text = (ROOT / WINDOW).read_text()
        self.assertIn("    AppTestKeys {}", text)
        self.app = appkeys.App(APP, fill, stubs=appkeys_test.Files.STUBS, stays=("listing.py", "findmnt"),
                               stand_ins={WINDOW: text.replace("    AppTestKeys {}", PROBE, 1)})
        self.addCleanup(self.app.close)
        self.app.until(lambda s: len(s["nav"]) == 6)
        self.settings = Path(self.app.env.get("XDG_CONFIG_HOME") or self.app.home / ".config") / "nightdrive/files/settings.json"

    def move(self, name, way):
        """The window's state after name was sent to the trash that way"""
        self.app.until(lambda s: self.app.call("probe", "pick", name) == "ok")
        if way == "drop":
            self.app.call("probe", "drop", (self.app.home / "Work" / name).as_uri())
            return self.app.state(200)
        if way == "menu":
            self.app.press("Menu")
            self.app.until(lambda s: "Move to Trash" in s["texts"])
            return self.app.press("Next", "Next", "Return", quiet=200)      # its last row
        return self.app.press({"d": "d", "chord": "ctrl+BackSpace"}[way], quiet=200)

    def choose(self, *keys):
        self.app.press("ctrl+,")
        self.app.until(lambda s: "Ask before moving to the trash" in s["texts"])
        self.app.press("Down", *keys, "Escape")
        self.app.until(lambda s: "Ask before moving to the trash" not in s["texts"])

    def test_each_choice(self):
        self.assertEqual(self.app.call("probe", "asks"), "keys", "as it was before there was a choice")
        for choice, keys in (("keys", ()), ("always", ("Left",)), ("never", ("Right", "Right"))):
            if keys:
                self.choose(*keys)
                self.assertEqual(json.loads(self.settings.read_text())["trashAsk"], choice)
            for way in WAYS:
                with self.subTest(choice=choice, way=way):
                    name = f"{choice}-{way}.txt"
                    file = self.app.home / "Work" / name
                    s = self.move(name, way)
                    if way in ASKS[choice]:
                        self.assertIn(name, question(s))
                        self.assertTrue(file.exists(), "not before the answer")
                        self.app.press("Return")
                    else:
                        self.assertEqual(question(s), "")
                    self.app.until(lambda s: not file.exists())
                    self.assertFalse(file.exists())
                    self.assertTrue((self.app.home / ".local/share/Trash/files" / name).exists())
                with self.subTest(choice=choice, way=way, kept=True):
                    self.assertIn("Kept", question(self.move("Kept", way)), "the sidebar's folder is always asked about")
                    self.app.press("Escape")
                    self.assertTrue((self.app.home / "Work/Kept").is_dir())
        self.app.call("probe", "drop", (self.app.home / "Work/Kept").as_uri() + "/")
        self.assertIn("Kept", question(self.app.state(200)), "named with a slash at its end too")
        self.app.press("Escape")
        self.assertIn("Slashed", question(self.move("Slashed", "d")), "a bookmark written with a slash at its end")
        self.app.press("Escape")
        # What asks with "never" too: d in another app's Open window, and all while the places aren't read
        for target, on, off, way in (("picker", "true", "false", "d"), ("known", "false", "true", "chord")):
            self.app.call("probe", target, on)
            self.assertIn("Beta", question(self.move("Beta", way)), target)
            self.app.press("Escape")
            self.app.call("probe", target, off)
        # Undo brings back what went unasked
        self.move("Alpha", "d")
        self.app.until(lambda s: not (self.app.home / "Work/Alpha").exists())
        self.app.press("ctrl+z")
        self.app.until(lambda s: (self.app.home / "Work/Alpha").exists())
        self.assertTrue((self.app.home / "Work/Alpha/note.txt").exists())

    def test_kept_for_the_next_start(self):
        self.choose("Right")
        self.app.until(lambda s: self.settings.exists())
        self.app.proc.terminate()
        self.app.proc.wait(30)
        self.app.lines.close()
        self.app.sock.close()
        Path(self.app.root, "log").write_text("")       # start() waits for the probe's line in it
        self.app.start()
        self.app.until(lambda s: len(s["nav"]) == 6)
        self.assertEqual(self.app.call("probe", "asks"), "never")


if __name__ == "__main__":
    unittest.main()
