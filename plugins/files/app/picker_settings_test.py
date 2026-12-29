#!/usr/bin/env python3
"""The settings (⌘,) in another app's Open window (#6266): `.github/ci/check.py --test
plugins/files/app/picker_settings_test.py`. picker.qml itself, offscreen: a choice made there is kept in Files'
settings.json, beside what Files wrote there meanwhile, and a change of Files' shows in it."""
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
ASK = "Ask before moving to the trash"
PROBE = """
    IpcHandler {
        target: "probe"
        function settings(): string { return JSON.stringify(shell.settings) }
        function set(key: string, value: string): void { shell.setting(key, value) }
    }
    // For tests, as the keys"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class PickerSettings(unittest.TestCase):
    def open(self, kept=None):
        def fill(home, env):
            appkeys_test.Files.fill(home, env)
            self.file = Path(env.get("XDG_CONFIG_HOME") or home / ".config") / "nightdrive/files/settings.json"
            if kept is not None:
                self.write(kept)
            pick = home / "pick"
            pick.mkdir()
            (pick / "request.json").write_text(json.dumps({
                "mode": "open", "title": "Open", "accept": "", "multiple": False, "directory": False, "name": "",
                "folder": str(home / "Work"), "file": "", "filters": [], "files": []}))
            env["FILES_PICK"] = str(pick)
        text = (ROOT / APP / "picker.qml").read_text()
        self.assertIn("\n    // For tests, as the keys", text)
        # `qs -p` on the app's folder starts its shell.qml: the picker in its place
        self.app = appkeys.App(APP, fill, stubs=appkeys_test.Files.STUBS, stays=("listing.py", "findmnt"),
                               stand_ins={APP + "/shell.qml": text.replace("\n    // For tests, as the keys", PROBE, 1)})
        self.addCleanup(self.app.close)
        self.app.until(lambda s: "Alpha" in s["texts"])

    def write(self, values):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        new = self.file.with_name("new")        # whole at once, as Files writes it
        new.write_text(json.dumps(values))
        new.replace(self.file)

    def shown(self):
        return json.loads(self.app.call("probe", "settings"))

    def kept(self):
        return json.loads(self.file.read_text())

    def test_kept_with_the_keys(self):
        self.open()
        self.app.press("ctrl+,")
        self.app.until(lambda s: ASK in s["texts"])
        self.app.press("Right", "Down", "Right", "Escape")
        self.app.until(lambda s: ASK not in s["texts"])
        self.assertNotIn("Unable to assign", self.app.output(), "all the window asks of its manager is there")
        self.assertEqual(self.kept(), {"layout": "compact", "trashAsk": "never"})
        self.app.call("picker", "cancel")
        self.app.proc.wait(30)
        self.assertEqual(self.kept(), {"layout": "compact", "trashAsk": "never"}, "after it closed")

    def test_files_own_change_stays(self):
        self.open({"layout": "normal", "trashAsk": "keys", "tile": 128})
        self.write({"layout": "normal", "trashAsk": "always", "tile": 192, "archive": "zip"})
        self.app.until(lambda s: self.shown().get("tile") == 192)
        self.assertEqual(self.shown()["trashAsk"], "always", "Files' change shows here")
        # Right after a write the watch hasn't told yet, the file is still what counts
        self.write({"layout": "normal", "trashAsk": "never", "tile": 256, "archive": "tar.gz"})
        self.app.call("probe", "set", "layout", "compact")
        self.assertEqual(self.kept(), {"layout": "compact", "trashAsk": "never", "tile": 256, "archive": "tar.gz"})
        self.assertEqual(self.shown(), self.kept())

    def test_a_broken_file(self):
        self.open({"layout": "compact", "trashAsk": "always"})
        self.file.write_text("{")
        self.app.call("probe", "set", "layout", "normal")
        self.assertEqual(self.kept(), {"layout": "normal", "trashAsk": "always"})


if __name__ == "__main__":
    unittest.main()
