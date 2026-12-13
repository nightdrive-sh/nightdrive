#!/usr/bin/env python3
"""Tailscale's menu's Wake (#4832): an offline machine `nightdrive wake` has learned has the button, the others don't, and
a press runs `nightdrive wake NAME`, with its end in a notification even when the menu is closed meanwhile. The real
menu in Quickshell, offscreen, with stand-ins for tailscale, nightdrive and notify-send.
Run: .github/ci/check.py --test plugins/tailscale/wake_test.py
(WAKE_SHOT=FILE.png WAKE_FONTS=~/.local/share/fonts as well: the menu's picture, with made-up machines)"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QS = HERE.parents[1] / "config/quickshell"

# What the menu is made of: not the whole shell, whose singletons need a screen to draw on
PARTS = ["Icons", "Theme", "LastState", "Sh", "WakeMachines", "MenuPointer", "MenuHeader", "MenuRow", "MenuSection",
         "MenuNote", "MenuButton", "BusyDots", "LevelRing", "Toggle"]
# The big preview is a layer over the screen, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed() }\n"


def peer(name, online=False, user=1, os_="linux", ip="0.1"):
    return {"DNSName": name + ".tail1234.ts.net.", "HostName": name, "TailscaleIPs": [f"100.64.{ip}"],
            "Online": online, "OS": os_, "UserID": user}


STATUS = {"BackendState": "Running", "Self": peer("laptop", True, ip="0.9"), "User": {"2": {"DisplayName": "Sam"}},
          "Peer": {"a": peer("server", True, ip="0.2"), "b": peer("Desk-PC", ip="0.3"), "c": peer("workstation-upstairs", ip="103.104"),
                   "d": peer("far-nas", ip="0.5"), "e": peer("phone", os_="iOS", ip="0.6"), "f": peer("sams-pc", user=2, ip="0.7")}}


def learned(name, home=False, via=""):
    return {"name": name, "mac": "02:00:00:00:00:01", "home": home, "via": via}


# far-nas: learned, but neither on this network nor with a helper, so it can't be woken from here
MACHINES = [learned("server", True), learned("desk-pc", via="helper"), learned("workstation-upstairs.tail1234.ts.net", True),
            learned("far-nas"), learned("sams-pc", True)]

FAKES = {
    "bin/tailscale": '#!/bin/sh\ncat "$HOME/status.json"\n',
    "bin/wl-copy": "#!/bin/sh\n",
    "bin/notify-send": '#!/bin/sh\nprintf "%s|" "$@" >> "$HOME/notes"; echo >> "$HOME/notes"\n',
    ".local/bin/nightdrive": """#!/bin/sh
[ "$2" = list ] && exec cat "$HOME/machines.json"
echo "$*" >> "$HOME/calls"
sleep 1.5
case $2 in
  desk-pc) echo '{"name": "desk-pc", "sent": true, "awake": true, "already": false, "seconds": 42}' ;;
  *) echo "no route" >&2; echo '{"error": "no route"}'; exit 1 ;;
esac
""",
}

SHELL = '''import QtQuick
import QtTest
import Quickshell
FloatingWindow {
    id: w
    implicitWidth: 320; implicitHeight: 460
    property var out: ({})
    TestEvent { id: events }
    function walk(it, f) { f(it); for (const c of it.children) walk(c, f) }
    function peers() {
        const r = {}
        walk(menu.item, it => { if (it.wakeName !== undefined) r[it.modelData.host] = it })
        return r
    }
    function state() {
        const r = {}, p = peers()
        for (const k in p) r[k] = { name: p[k].wakeName, waking: p[k].waking, height: p[k].height,
                                    button: button(p[k]).visible }
        return r
    }
    function button(p) { let b = null; walk(p, it => { if (typeof it.navActivate === "function" && it.lit !== undefined) b = it }); return b }
    Rectangle {
        id: bg
        anchors.fill: parent
        color: Theme.bg
        Loader { id: menu; x: 14; y: 14; width: parent.width - 28; source: "file://%MENU%" }
    }
    property var steps: [
        () => { menu.item.offlineOpen = true; menu.item.openOwner = "Sam" },
        () => { out.start = state() },
        () => {   // a double click on a long name's IP copies it, with Wake staying where it was
            const p = peers()["workstation-upstairs"], b = button(p)
            for (let i = 0; i < 2; i++) events.mouseClick(p, b.x + b.width + 16, p.height / 2, Qt.LeftButton, Qt.NoModifier, -1)
            out.ip = { copied: menu.item.copied, x: b.x }
        },
        () => { out.ip.after = button(peers()["workstation-upstairs"]).x; out.ip.waking = Object.keys(WakeMachines.waking).length
                menu.item.copied = "" },
        () => {
            const shot = Quickshell.env("WAKE_SHOT")
            if (shot) bg.grabToImage(r => r.saveToFile(shot), Qt.size(bg.width * 2, bg.height * 2))
        },
        () => { const p = peers(); const b = button(p["Desk-PC"])
            for (let i = 0; i < 2; i++) events.mouseClick(b, b.width / 2, b.height / 2, Qt.LeftButton, Qt.NoModifier, -1)
            out.copied = menu.item.copied
            button(p["workstation-upstairs"]).navActivate() },
        () => { out.waking = state() },
        () => {
            const shot = Quickshell.env("WAKE_SHOT")
            if (shot) bg.grabToImage(r => r.saveToFile(shot.replace(".png", "-waking.png")), Qt.size(bg.width * 2, bg.height * 2))
        },
        () => { menu.active = false },   // closed while it waits
        () => {}, () => {}, () => {}, () => {}, () => {}, () => {},
        () => { out.left = Object.keys(WakeMachines.waking).length },
    ]
    property int at: 0
    Timer {
        running: true; repeat: true; interval: 400
        onTriggered: {
            if (w.at === 0 && !(menu.item && menu.item.peers.length && WakeMachines.machines.length)) return
            if (w.at < w.steps.length) { w.steps[w.at++](); return }
            console.warn("RESULT " + JSON.stringify(w.out))
            running = false
            Qt.quit()
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Wake(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            home, app = Path(tmp) / "home", Path(tmp) / "app"
            app.mkdir()
            for name in PARTS:
                (app / f"{name}.qml").symlink_to(QS / f"{name}.qml")
            (app / "qmldir").write_text("".join(line + "\n" for line in (QS / "qmldir").read_text().splitlines()
                                                if line.split()[-1:] and line.split()[-1].removesuffix(".qml") in PARTS))
            (app / "kit").mkdir()
            for f in (QS / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit/AppImagePreview.qml").write_text(PREVIEW)
            (app / "shell.qml").write_text(SHELL.replace("%MENU%", str(HERE / "TailscaleMenu.qml")))
            for name, text in FAKES.items():
                p = home / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
                p.chmod(0o755)
            fonts = os.environ.get("WAKE_FONTS")   # the picture's icons: the throwaway home has no icon font
            if fonts:
                (home / ".local/share").mkdir(parents=True, exist_ok=True)
                (home / ".local/share/fonts").symlink_to(fonts)
            (home / "status.json").write_text(json.dumps(STATUS))
            (home / "machines.json").write_text(json.dumps({"machines": MACHINES}))
            env = dict(os.environ, HOME=str(home), PATH=f"{home}/bin:{os.environ['PATH']}",
                       QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            read = lambda n: (home / n).read_text().splitlines() if (home / n).exists() else []
            cls.calls, cls.notes = read("calls"), read("notes")
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("the menu didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_only_offline_learned_machines_of_ones_own_have_it(self):
        s = self.r["start"]
        self.assertEqual({k: v["name"] for k, v in s.items() if v["button"]},
                         {"Desk-PC": "desk-pc", "workstation-upstairs": "workstation-upstairs.tail1234.ts.net"}, s)
        self.assertEqual(len(s), 6, "every machine is listed")
        self.assertEqual({v["height"] for v in s.values()}, {34})

    def test_copying_the_ip_leaves_wake_in_its_place(self):
        ip = self.r["ip"]
        self.assertEqual((ip["copied"], ip["waking"]), ("100.64.103.104", 0), ip)
        # Without the icon font (this home has none) the check and the copy icon differ by a few px
        self.assertAlmostEqual(ip["after"], ip["x"], delta=5)

    def test_a_press_wakes_once(self):
        self.assertEqual(sorted(self.calls), ["wake desk-pc --json", "wake workstation-upstairs.tail1234.ts.net --json"])
        self.assertEqual(self.r["copied"], "", "a double click's second press is not the row's")
        s = self.r["waking"]["Desk-PC"]
        self.assertEqual((s["waking"], s["button"]), (True, False), s)

    def test_its_end_is_told_with_the_menu_closed(self):
        self.assertEqual(self.r["left"], 0)
        self.assertEqual(sorted(self.notes),
                         ["-a|Tailscale|--|desk-pc is awake|It answered after 42 s|",
                          "-a|Tailscale|-u|critical|--|workstation-upstairs.tail1234.ts.net wasn't woken|no route|"])


if __name__ == "__main__":
    unittest.main()
