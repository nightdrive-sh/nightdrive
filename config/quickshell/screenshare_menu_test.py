#!/usr/bin/env python3
"""The top bar's screen-share menu (#5058, ScreenshareMenu.qml): who looks at this screen through `nightdrive connect`
and whether Companion's Desktop view has it, each stopped by its own click. The real menu in Quickshell, offscreen,
with stand-ins for nightdrive and wayvncctl. Run: .github/ci/check.py --test config/quickshell/screenshare_menu_test.py
(MENU_SHOTS=DIR MENU_FONTS=~/.local/share/fonts as well: its picture)"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# What the menu is made of, linked beside it: loaded from its own folder, it would bring the whole shell's types along
PARTS = ["ScreenshareMenu", "Icons", "Theme", "Sh", "MenuPointer", "MenuPill", "MenuHeader", "MenuRow", "MenuSection", "MenuNote", "MenuButton",
         "BusyDots", "LevelRing", "Toggle"]
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed() }\n"

VIEWERS = {"viewers": [{"id": "0123abcd0123abcd", "viewer": "laptop", "output": "HDMI-A-1", "since": 1765650000},
                       {"id": "4567cdef4567cdef", "viewer": "studio", "output": "DP-1", "since": 1765651800}]}
FAKES = {
    ".local/bin/nightdrive": """#!/bin/sh
[ "$2" = viewers ] && exec cat "$HOME/viewers.json"
echo "$*" >> "$HOME/calls"
# Stopped: the next read lists the others only
[ "$2" = stop ] && python3 -c 'import json,sys; p=sys.argv[1]; j=json.load(open(p)); j["viewers"]=[v for v in j["viewers"] if v["id"]!=sys.argv[2]]; json.dump(j,open(p,"w"))' "$HOME/viewers.json" "$3"
""",
    "bin/wayvncctl": '#!/bin/sh\necho "wayvncctl $*" >> "$HOME/calls"\n',
}

SHELL = '''import QtQuick
import Quickshell
FloatingWindow {
    id: w
    implicitWidth: 320; implicitHeight: 330
    property var out: ({})
    property int closes: 0
    function walk(it, f) { f(it); for (const c of it.children) walk(c, f) }
    function rows() { const r = []; walk(menu.item, it => { if (it.navActivate && it.label !== undefined && it.visible) r.push(it) }); return r }
    function shot(name) {
        const dir = Quickshell.env("MENU_SHOTS")
        MenuPointer.pointerAway = true
        if (dir) bg.grabToImage(r => r.saveToFile(dir + "/" + name + ".png"), Qt.size(bg.width * 2, bg.height * 2))
    }
    Rectangle {
        id: bg
        anchors.fill: parent
        color: Theme.bg
        Loader { id: menu; x: 14; y: 14; width: parent.width - 28; source: "ScreenshareMenu.qml" }
    }
    Connections { target: menu.item; function onClose() { w.closes++ } }
    property var steps: [
        () => { menu.item.companion = { watched: true }   // as Companion's state.json would say
                out.rows = rows().map(r => [r.label, r.detail]); shot("screenshare") },
        () => { rows()[0].navActivate() },
        () => { out.after = menu.item.viewers.map(v => v.viewer); out.closesAfterOne = w.closes },
    ]
    property int at: 0
    Timer {
        running: true; repeat: true; interval: 500
        onTriggered: {
            if (w.at === 0 && !(menu.item && menu.item.viewers.length)) return
            if (w.at < w.steps.length) { w.steps[w.at++](); return }
            console.warn("RESULT " + JSON.stringify(w.out))
            running = false
            Qt.quit()
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ScreenshareMenu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            home, app = Path(tmp) / "home", Path(tmp) / "app"
            app.mkdir()
            for name in PARTS:
                (app / f"{name}.qml").symlink_to(HERE / f"{name}.qml")
            (app / "qmldir").write_text("".join(line + "\n" for line in (HERE / "qmldir").read_text().splitlines()
                                                if line.split()[-1:] and line.split()[-1].removesuffix(".qml") in PARTS))
            (app / "kit").mkdir()
            for f in (HERE / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit/AppImagePreview.qml").write_text(PREVIEW)
            (app / "shell.qml").write_text(SHELL)
            for name, text in FAKES.items():
                p = home / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
                p.chmod(0o755)
            fonts = os.environ.get("MENU_FONTS")
            if fonts:
                (home / ".local/share").mkdir(parents=True, exist_ok=True)
                (home / ".local/share/fonts").symlink_to(fonts)
            (home / "viewers.json").write_text(json.dumps(VIEWERS))
            run_dir = Path(tmp) / "run"
            run_dir.mkdir(mode=0o700)
            env = dict(os.environ, HOME=str(home), PATH=f"{home}/bin:{os.environ['PATH']}", XDG_RUNTIME_DIR=str(run_dir),
                       QT_QPA_PLATFORM="offscreen", NO_COLOR="1", TZ="UTC")
            env.pop("WAYLAND_DISPLAY", None)
            try:
                run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=int(os.environ.get("MENU_TIMEOUT", "60")))
            except subprocess.TimeoutExpired as e:
                raise AssertionError("the menu didn't finish:\n" + str(e.stdout)[-2000:] + str(e.stderr)[-4000:]) from None
            cls.calls = (home / "calls").read_text().splitlines() if (home / "calls").exists() else []
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        if not found:
            raise AssertionError("the menu didn't run:\n" + (run.stdout + run.stderr)[-4000:])
        cls.r = json.loads(found.group(1))

    def test_it_lists_who_looks_and_companion(self):
        self.assertEqual(self.r["rows"], [["laptop", "HDMI-A-1  ·  since 18:20"], ["studio", "DP-1  ·  since 18:50"],
                                          ["Companion", "Desktop view"], ["Stop all", None]])

    def test_a_click_stops_that_one_only(self):
        self.assertEqual(self.calls, ["connect stop 0123abcd0123abcd"])
        self.assertEqual(self.r["after"], ["studio"])
        self.assertEqual(self.r["closesAfterOne"], 0, "others still look: the menu stays")


if __name__ == "__main__":
    unittest.main()
