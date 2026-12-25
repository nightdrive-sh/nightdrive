#!/usr/bin/env python3
"""Recorder's place over a crash, a restart and the user's close (RecorderKeep.qml, #5906; kit/placeapp.py runs it): a
recording far down the list, played halfway, its transcript scrolled. Made-up recordings of silence, and the sound
programs are stand-ins (lib/fake_*.py): nothing is recorded or played."""
import os
import wave
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402

LIB = ROOT / "plugins/recorder/lib"


class Recorder(placeapp.Case):
    name = "recorder"
    fields = """
            function read(): string {
                const v = recordingList.view, t = view.transcript.view
                return JSON.stringify({ ready: store.loaded && store.told && recorderKeep.kept === null, picked: store.picked, at: player.position,
                    playing: player.playing, state: store.state, expanded: win.expanded, top: v.indexAt(100, v.contentY + 3), y: Math.round(t.contentY), text: view.transcript.paragraphs.length })
            }
            function go(): void { store.pickAt(40); player.position = 1.5; Qt.callLater(() => recordingList.view.positionViewAtIndex(36, ListView.Beginning)); scroller.start() }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("recorder")
        self.probe()
        self.put_in("shell.qml", "        IpcHandler {\n            id: probe", """
        Timer { id: scroller; interval: 100; repeat: true; onTriggered: { const t = view.transcript.view; if (t.contentHeight > t.height + 300) { t.contentY = 300; stop() } } }
""")
        home = self.root / "home"
        bin_ = home / "bin"
        bin_.mkdir()
        for name in ("pw-record", "pw-cat", "pw-play", "pw-dump", "wpctl", "pactl", "voxtype", "ffmpeg", "ffplay", "hyprctl"):
            (bin_ / name).write_text('#!/bin/sh\necho "$0 $*" >> "$HOME/asked"\nexit 1\n')
            (bin_ / name).chmod(0o755)
        self.env.update(PATH=f"{bin_}:{self.env['PATH']}", RECORDER_PACTL=str(LIB / "fake_pactl.py"),
                        RECORDER_PW_RECORD=str(LIB / "fake_pw_record.py"), FAKE_PACTL_STATE=str(home / "pactl.json"))
        self.folder = home / "Recordings"
        self.folder.mkdir()
        for i in range(60):
            path = self.folder / f"Recording {i:02}.wav"
            with wave.open(str(path), "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", ""))
                w.writeframes(bytes(16000 * 3))
            os.utime(path, (1767254400 + 60 * i,) * 2)
        (self.folder / "Recording 19.txt").write_text("\n\n".join(f"[00:{i:02}] Words of paragraph {i}." for i in range(60)))

    def there(self, now):
        return now["picked"] == "Recording 19" and now["at"] == 1.5 and now["top"] == 36 and now["y"] == 300

    def rest(self, now):
        return (now["picked"], now["at"], now["top"]) == ("Recording 59", 0, 0)

    def back(self, was):
        super().back(was)
        self.assertFalse(was["playing"])
        self.assertEqual(was["state"], "idle")

    def test_a_recording_that_is_gone(self):
        self.went()
        self.restart()
        (self.folder / "Recording 19.wav").unlink()
        self.start()
        now = self.still()
        self.assertEqual((now["picked"], now["at"]), ("Recording 59", 0))


if __name__ == "__main__":
    unittest.main()
