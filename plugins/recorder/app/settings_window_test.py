#!/usr/bin/env python3
"""Recorder's settings (⌘,) with the keys (#6273): `.github/ci/check.py --test plugins/recorder/app/settings_window_test.py`.
The window itself, offscreen: each row's change is kept in settings.json, the folder also when the panel is closed from its
field, and the language is there only for the qualities that take one."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/recorder/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

FOLDER, LANGUAGE = "Save recordings in", "Spoken language"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Settings(unittest.TestCase):
    def setUp(self):
        case = appkeys_test.Recorder

        def fill(home, env):
            case.fill(home, env)
            self.file = Path(env.get("XDG_CONFIG_HOME") or home / ".config") / "recorder/settings.json"
        self.app = appkeys.App(case.FOLDER, fill, stubs=case.STUBS, env=case.ENV)
        self.addCleanup(self.app.close)
        self.shows(lambda s: "Recording 4" in s["texts"])
        self.app.press("ctrl+,")
        # The qualities' names come from `recorder models`
        self.shows(lambda s: FOLDER in s["texts"] and "Better" in s["texts"])

    def shows(self, test, why=None):
        """until gives up without a word: the state it ended in is looked at"""
        s = self.app.until(test, 15)
        self.assertTrue(s and test(s), why or s.get("texts"))

    def kept(self, **want):
        def there(_):
            try:
                got = json.loads(self.file.read_text())
            except (OSError, ValueError):
                return False
            return all(got[k] == v for k, v in want.items())
        self.shows(there, "settings.json has %s" % want)

    def test_each_row(self):
        self.assertNotIn(LANGUAGE, self.app.state()["texts"], "Fast finds the language itself")
        self.app.press("Down", "Return")
        self.kept(transcribe_on_save=False)
        self.app.press("Down", "Right")
        self.kept(model="medium")
        self.shows(lambda s: LANGUAGE in s["texts"])
        self.app.press("Down", "Right")
        self.kept(model="medium", language="fi", transcribe_on_save=False)
        self.app.press("Escape")
        self.shows(lambda s: FOLDER not in s["texts"])

    def test_the_folder(self):
        self.app.press("Return", "End", "2", "Return")
        self.kept(folder="~/Recordings2")
        self.app.press("Return", "End", "3", "Escape")      # taken back
        self.app.press("Return", "End", "4", "ctrl+,")      # closed from the field: saved
        self.shows(lambda s: FOLDER not in s["texts"])
        self.kept(folder="~/Recordings24")

    def test_t_without_the_model(self):
        """What the window says is for its reader: no command, which the terminal has."""
        self.app.press("Escape")
        self.shows(lambda s: FOLDER not in s["texts"])
        # The voxtype stand-in is the other qualities': only this one isn't there. Under Transcribe, and in the toast
        texts = self.app.press("t")["texts"]
        self.assertEqual(sum(t.startswith("Fast transcription isn't installed yet.") for t in texts), 2, texts)


if __name__ == "__main__":
    unittest.main()
