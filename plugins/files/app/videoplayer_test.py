#!/usr/bin/env python3
"""The previews' video player loads Qt Multimedia only as a video plays (VideoPlayer.qml, #5942):
`.github/ci/check.py --test plugins/files/app/videoplayer_test.py`. It runs in Quickshell (offscreen) on a made-up video
without sound: a video only picked makes no surface, Play and a seek asked before there is one are done once it is there
(the seek paused), another file picked meanwhile isn't played, and the big preview's autoplay plays its first video."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import qs
import qs.kit
import "Video.js" as Video
ShellRoot {
    id: root
    readonly property string a: "%(a)s"
    readonly property string b: "%(b)s"
    property var log: ({})
    component P: VideoPlayer {
        c: QtObject { property string font: "Sans"; property color accent: "red"; property color primary: "red"
            property color text: "white"; property color faint: "gray"; property color dim: "gray"; property color line: "gray" }
        duration: 10
    }
    Item {
        P { id: played }
        P { id: sought }
        P { id: left }
        P { id: auto; autoplay: true }
    }
    function note(what, p) {
        log[what] = { surface: !!p.surface, playing: p.playing, position: p.surface ? p.surface.position : 0, error: p.error }
    }
    Component.onCompleted: {
        if (!Video.supported(root)) { console.warn("RESULT null"); Qt.quit() }
        note("started", auto)
        played.path = sought.path = left.path = a
        picked.start()
    }
    Timer {
        id: picked; interval: 200
        onTriggered: {
            root.note("picked", played)
            played.toggle(); sought.seek(4)
            left.toggle(); left.path = root.b
            auto.path = root.a
            done.start()
        }
    }
    Timer {
        id: done; interval: 100; repeat: true
        property int waited: 0
        onTriggered: {
            const there = played.surface && played.surface.position > 0.2 && auto.surface && auto.surface.position > 0.2
                && sought.surface && sought.surface.position > 0
            if (!there && ++waited < 150) return
            root.note("played", played); root.note("sought", sought); root.note("left", left); root.note("auto", auto)
            console.warn("RESULT " + JSON.stringify(root.log))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs") and shutil.which("ffmpeg"), "needs Quickshell (qs) and ffmpeg")
class VideoPlayerLoads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        video = Path(cls.tmp, "a.mp4")
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=size=160x90:rate=25:duration=10", "-c:v", "mpeg4", str(video)], check=True, timeout=60)
        shutil.copy(video, Path(cls.tmp, "b.mp4"))
        # The app's files beside the shell: Quickshell takes no import from outside its folder
        app = Path(cls.tmp, "app")
        app.mkdir()
        for f in HERE.iterdir():
            if f.suffix in (".qml", ".js") and f.name != "shell.qml":
                (app / f.name).symlink_to(f.resolve())
        (app / "kit").symlink_to((HERE / "kit").resolve())
        (app / "shell.qml").write_text(RUNNER % {"a": video, "b": Path(cls.tmp, "b.mp4")})
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=cls.tmp + "/cache")
        run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        line = next((l for l in (run.stdout + run.stderr).splitlines() if "RESULT " in l), None)
        if line is None:
            raise AssertionError("no result from qs:\n" + run.stdout + run.stderr)
        cls.log = json.loads(line.split("RESULT ", 1)[1])
        if cls.log is None:
            raise unittest.SkipTest("needs Qt Multimedia (qt6-qtmultimedia)")

    def test_nothing_is_loaded_before_a_video_plays(self):
        self.assertFalse(self.log["started"]["surface"])
        self.assertFalse(self.log["picked"]["surface"], "a video only picked loaded it")

    def test_play_plays_the_first_video(self):
        self.assertTrue(self.log["played"]["playing"], self.log)
        self.assertGreater(self.log["played"]["position"], 0.2)

    def test_a_seek_first_opens_it_paused_there(self):
        self.assertFalse(self.log["sought"]["playing"])
        self.assertAlmostEqual(self.log["sought"]["position"], 4, delta=0.5)

    def test_another_file_picked_isnt_played(self):
        self.assertFalse(self.log["left"]["playing"])

    def test_autoplay_plays_the_first_video(self):
        self.assertTrue(self.log["auto"]["playing"], self.log)


if __name__ == "__main__":
    sys.exit(unittest.main())
