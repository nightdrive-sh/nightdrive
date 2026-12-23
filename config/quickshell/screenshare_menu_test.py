#!/usr/bin/env python3
"""The top bar's screen-share menu (#5058, ScreenshareMenu.qml): whose screens are open here, each brought forward by a
click and closed by its ✕ (#5826); who looks at this screen through `nightdrive connect` and whether Companion's Desktop
view has it, each stopped by its own click. The real menu in Quickshell, offscreen,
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
PARTS = ["ScreenshareMenu", "Icons", "Theme", "Sh", "MenuPointer", "MenuPill", "MenuHeader", "MenuRow", "MenuRowButton", "ConnectScreens", "MenuSection", "MenuNote", "MenuButton",
         "BusyDots", "LevelRing", "Toggle"]
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed() }\n"

VIEWERS = {"viewers": [{"id": "0123abcd0123abcd", "viewer": "laptop", "output": "HDMI-A-1", "since": 1765650000},
                       {"id": "4567cdef4567cdef", "viewer": "studio", "output": "DP-1", "since": 1765651800}]}
VIEWING = {"viewing": [{"name": "tower", "output": "", "since": 1765650000, "open": True},
                       {"name": "attic", "output": "DP-2", "since": 1765651800, "open": True},
                       {"name": "slow", "output": "", "since": 0, "open": False}]}
FAKES = {
    ".local/bin/nightdrive": """#!/bin/sh
[ "$2" = viewers ] && exec cat "$HOME/viewers.json"
[ "$2" = viewing ] && exec cat "$HOME/viewing.json"
[ "$2" = --json ] && exec echo '{"machines": []}'
echo "$*" >> "$HOME/calls"
[ "$2" = close ] && { sleep 0.8; python3 -c 'import json,sys; p=sys.argv[1]; j=json.load(open(p)); j["viewing"]=[v for v in j["viewing"] if v["name"]!=sys.argv[2]]; json.dump(j,open(p,"w"))' "$HOME/viewing.json" "$3"; echo '{}'; }
# Stopped: the next read lists the others only
[ "$2" = stop ] && python3 -c 'import json,sys; p=sys.argv[1]; j=json.load(open(p)); j["viewers"]=[v for v in j["viewers"] if v["id"]!=sys.argv[2]]; json.dump(j,open(p,"w"))' "$HOME/viewers.json" "$3"
""",
    "bin/wayvncctl": '#!/bin/sh\necho "wayvncctl $*" >> "$HOME/calls"\n',
}

SHELL = '''import QtQuick
import Quickshell
FloatingWindow {
    id: w
    implicitWidth: 320; implicitHeight: 500
    property var out: ({})
    property int closes: 0
    function walk(it, f) { f(it); for (const c of it.children) walk(c, f) }
    function rows() { const r = []; walk(menu.item, it => { if (it.navActivate && it.label !== undefined && it.visible) r.push(it) }); return r }
    function screens() { const r = []; walk(menu.item, it => { if (it.closeButton !== undefined) r.push(it) }); return r }
    function row(label) { return rows().find(r => r.label === label) }
    function shot(name) {
        const dir = Quickshell.env("MENU_SHOTS")
        MenuPointer.pointerAway = true
        if (dir) bg.grabToImage(r => r.saveToFile(dir + "/" + name + ".png"), Qt.size(bg.width * 2, bg.height * 2))
    }
    Rectangle {
        id: bg
        anchors.fill: parent
        color: Theme.bg
        Loader { id: menu; x: 14; y: 14; width: parent.width - 28 }
    }
    Connections { target: menu.item; function onClose() { w.closes++ } }
    // The list as the last time the menu was open left it: gone before the first read
    Component.onCompleted: { ConnectScreens.viewing = [{ name: "gone", output: "", since: 1, open: true }]; menu.source = "ScreenshareMenu.qml"
                             out.atOpen = menu.item.viewing.length }
    property var steps: [
        () => { menu.item.companion = { watched: true }   // as Companion's state.json would say
                out.rows = rows().map(r => [r.label, r.detail]); shot("screenshare")
                out.untimed = [menu.item.since('', 0), menu.item.since('DP-1', 0)]
                out.keys = screens().map(s => [s.row.navEnabled, s.closeButton.navEnabled]) },
        () => { row("laptop").navActivate() },
        () => { out.after = menu.item.viewers.map(v => v.viewer); out.closesAfterOne = w.closes
                screens()[1].closeButton.navActivate()
                out.closing = [screens()[1].row.busy, screens()[1].closeButton.visible] },
        () => {}, () => {}, () => {},
        () => { out.viewingAfter = menu.item.viewing.map(v => v.name); out.closesAfterClose = w.closes
                row("tower").navActivate(); out.closesAfterShow = w.closes },
        () => {},
        () => { // the last thing listed closed from the menu takes the menu with it
                menu.item.companion = null; menu.item.viewers = []; w.closes = 0
                ConnectScreens.viewing = [{ name: "tower", output: "", since: 1, open: true }]
                menu.item.closed = true; ConnectScreens.viewing = []; out.closesAtLast = w.closes },
    ]
    property int at: 0
    Timer {
        running: true; repeat: true; interval: 500
        onTriggered: {
            if (w.at === 0 && !(menu.item && menu.item.viewers.length && menu.item.viewing.length)) return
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
            (home / "viewing.json").write_text(json.dumps(VIEWING))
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

    def test_it_lists_both_ways(self):
        self.assertEqual(self.r["rows"][:3], [["tower", "since 18:20"], ["attic", "DP-2  ·  since 18:50"],
                                              ["slow", self.r["rows"][2][1]]])
        self.assertEqual(self.r["rows"][3:], [["laptop", "HDMI-A-1  ·  since 18:20"], ["studio", "DP-1  ·  since 18:50"],
                                          ["Companion", "Desktop view"], ["Stop all", None]])

    def test_one_still_connecting_can_only_be_closed(self):
        self.assertEqual(self.r["keys"], [[True, True], [True, True], [False, True]])

    def test_a_click_stops_that_one_only(self):
        self.assertEqual(self.calls[0], "connect stop 0123abcd0123abcd")
        self.assertEqual(self.r["after"], ["studio"])
        self.assertEqual(self.r["closesAfterOne"], 0, "others still look: the menu stays")

    def test_x_closes_that_screen_and_a_click_brings_one_forward(self):
        self.assertEqual(self.calls[1:], ["connect close attic --json", "connect show tower --json"])
        self.assertEqual(self.r["untimed"], ["", "DP-1"], "a session from before the update: no 1970")
        self.assertEqual(self.r["closing"], [True, False], "dots while its session ends")
        self.assertEqual(self.r["viewingAfter"], ["tower", "slow"])
        self.assertEqual((self.r["closesAfterClose"], self.r["closesAfterShow"]), (0, 1))

    def test_it_opens_without_the_last_times_list(self):
        self.assertEqual(self.r["atOpen"], 0)

    def test_the_menu_goes_with_the_last_one_closed(self):
        self.assertEqual(self.r["closesAtLast"], 1)


if __name__ == "__main__":
    unittest.main()
