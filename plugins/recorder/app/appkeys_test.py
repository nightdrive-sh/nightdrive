#!/usr/bin/env python3
"""The shared keys in Recorder's window (kit/appkeys_case.py, #5667), on five made-up recordings of silence. No sound is
recorded or played: the sound programs are stand-ins (lib/fake_*.py) that hear and play nothing."""
import os
import re
import sys
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

LIB = ROOT / "plugins/recorder/lib"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Recorder(appkeys_case.Case):
    APP, FOLDER = "recorder", "plugins/recorder/app"
    PLACES = {"list": ["j"], "narrow list": ["j"], "narrow recording": ["j", "Return"]}
    STUBS = {n: "#!/bin/sh\nexit 1\n" for n in ("pw-record", "pw-cat", "pw-play", "pw-dump", "wpctl", "pactl", "voxtype")}
    ENV = {"RECORDER_PACTL": str(LIB / "fake_pactl.py"), "RECORDER_PW_RECORD": str(LIB / "fake_pw_record.py")}

    # Shown on its own page, a recording is told by its file's name there; the strip while recording by Pause
    def pick(self, s):
        shown = next((int(m[1]) for t in s["texts"] if (m := re.search(r"/Recording (\d)\.wav$", t))), None)
        return super().pick(s) if shown is None else 4 - shown

    def right(self, token, a, b):
        kind, page = appkeys_case.OWNER[token], not a["rows"]
        if kind == "new":
            return "Pause" in b["texts"]
        if page and kind in ("move", "ends", "select"):     # the marks are in the list
            last = lambda i: max(0, min(4, i))
            want = {"↑": -1, "k": -1, "⇧↑": -1, "gg": -4, "Home": -4, "⇧G": 4, "End": 4}.get(token, 1)
            return self.pick(b) == last(self.pick(a) + want)
        if page and kind == "delete":
            return any(t.startswith("Moved Recording") for t in b["texts"])
        if page and kind == "back":
            return bool(b["rows"])
        return super().right(token, a, b)

    @classmethod
    def fill(cls, home, env):
        env["FAKE_PACTL_STATE"] = str(home / "pactl.json")
        folder = home / "Recordings"
        folder.mkdir()
        for i in range(5):
            path = folder / ("Recording %d.wav" % i)
            with wave.open(str(path), "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", ""))
                w.writeframes(bytes(16000))
            os.utime(path, (1767254400 + 60 * i,) * 2)

    def test_tab_while_recording(self):
        """Tab and ⇧Tab go between the strip and the recordings, the only two panes there are."""
        app = self.fresh()
        app.press("n")
        self.assertEqual(app.until(lambda s: "Pause" in s["texts"])["rows"], [])
        self.assertTrue(app.press("Tab")["rows"])
        self.assertEqual(app.press("shift+Tab")["rows"], [])


if __name__ == "__main__":
    appkeys_case.main()
