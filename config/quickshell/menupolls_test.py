#!/usr/bin/env python3
"""The bar's menus read their data every second or few while open (#5780). A read that finds nothing new leaves the rows as
they are, and the keys' selection on them, and one that does shows it; the Sound menu's two lists read PipeWire once
between them (pw-dump's 600 kB of JSON is parsed on the UI thread). The real menus in Quickshell, offscreen, with
stand-ins for the commands. Run: .github/ci/check.py --test config/quickshell/menupolls_test.py"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed() }\n"


def node(i, name, desc, cls):
    return {"id": i, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": name, "node.description": desc, "media.class": cls}}}


def dump(default, headset=False):
    more = [node(60, "hs-out", "Headset", "Audio/Sink"), node(61, "hs-in", "Headset", "Audio/Source")] if headset else []
    return json.dumps(more + [{"id": 1, "type": "PipeWire:Interface:Metadata", "metadata": [{"key": "default.audio.sink", "value": {"name": default}},
                                                                                     {"key": "default.audio.source", "value": {"name": "mic"}}]},
                       node(40, "speakers", "MacBook Pro Speakers", "Audio/Sink"), node(41, "usb", "Scarlett", "Audio/Sink"),
                       node(50, "mic", "MacBook Pro Microphone", "Audio/Source")])


BT = {"01": ("My Headphones", "yes", "yes"), "02": ("Old Speaker", "yes", "no")}
FAKES = {
    "bin/pw-dump": 'echo dump >> "$HOME/calls"; cat "$HOME/dump"',
    "bin/pw-record": "exec sleep 30",
    "bin/wpctl": 'case "$1" in get-volume) cat "$HOME/volume" ;; *) echo "wpctl $*" >> "$HOME/calls" ;; esac',
    "bin/systemctl": "exit 0",
    "bin/bluetoothctl": 'case "$1" in\n show) echo "Powered: yes" ;;\n devices) [ "$2" = Paired ] || printf "Device 01 My Headphones\\nDevice 02 Old Speaker\\n" ;;\n'
                        ' info) printf "\\tName: x\\n\\tPaired: yes\\n\\tBonded: yes\\n\\tConnected: %s\\n" "$(cat "$HOME/bt$2")" ;;\nesac',
    "bin/nmcli": 'case "$*" in\n "radio wifi") echo enabled ;;\n *"wifi list"*) cat "$HOME/nets" ;;\n "-t -f TYPE device") echo wifi ;;\n esac',
    "bin/curl": "echo 192.0.2.1",
    ".config/hypr/scripts/bt-mic": "echo '[]'",
    ".config/hypr/scripts/bt-pair": "exit 0",
    ".config/hypr/scripts/bt-control": 'echo "bt-control $*" >> "$HOME/calls"; echo "Bluetooth is off by a hardware switch" >&2; exit 1',
    ".config/hypr/scripts/battery-steps": "",
    ".config/hypr/scripts/wifi-saved": 'if [ "$1" = ssids ]; then echo Home; else echo "wifi-saved $*" >> "$HOME/calls"; echo "Error: no luck" >&2; exit 1; fi',
    ".config/hypr/scripts/wifi-info": "echo '{\"ping\": '$RANDOM'}'",
    ".config/hypr/scripts/wifi-reset": "echo '{\"stuck\": false}'",
    ".config/hypr/scripts/net-primary": "echo '{}'",
}
DATA = {"dump": dump("speakers"), "volume": "Volume: 0.40\n", "bt01": "yes\n", "bt02": "no\n",
        "nets": "*:Home:80:WPA2\n:Open one:60:\n:Locked:40:WPA2\n"}

SHELL = '''import QtQuick
import Quickshell
FloatingWindow {
    id: w
    implicitWidth: 340; implicitHeight: 900
    property var out: ({})
    property string name: Quickshell.env("MENU")
    property var picked: null
    property string was: ""
    function walk(it, f) { f(it); for (const c of it.children) walk(c, f) }
    function rows() { const r = []; walk(menu.item, it => { if (it.navActivate && it.checkIcon !== undefined && it.visible) r.push(it) }); return r }
    function row(label) { return rows().find(r => r.label === label) || null }
    function show() { return rows().map(r => [r.label, r.checkIcon === "check", r.navSelected]) }
    Loader { id: menu; width: 300; source: w.name + ".qml" }
    // Written by the shell, read by the next poll
    function write(file, text) { Quickshell.execDetached(["sh", "-c", 'printf %s "$2" > "$HOME/$1.new"; mv "$HOME/$1.new" "$HOME/$1"', "_", file, text]) }
    readonly property var play: ({
        VolumeMenu: { row: "Scarlett", change: () => write("dump", Quickshell.env("DUMP2")) },
        BluetoothMenu: { row: "Old Speaker", change: () => write("bt02", "yes") },
        WifiMenu: { row: "Open one", change: () => write("nets", "*:Home:80:WPA2\\n:Open one:60:\\n:New one:50:\\n") },
    })[name]
    property int at: 0
    property var steps: [
        () => { picked = row(play.row); picked.navSelected = true; out.first = show() },
        () => {}, () => {}, () => {},     // polls that find nothing new
        () => { out.kept = picked !== null && row(play.row) === picked && picked.navSelected; play.change() },
        () => {}, () => {}, () => {},
        () => { out.changed = show()
                if (name === "WifiMenu") { row("Open one").navActivate() }
                if (name === "BluetoothMenu") walk(menu.item, it => { if (it.showToggle === true) it.toggled() }) },
        () => {}, () => { const notes = []; walk(menu.item, it => { if (it.variant === "danger" && it.visible) notes.push(it.text) }); out.error = notes },
    ]
    Timer {
        running: true; repeat: true; interval: w.at === 0 ? 100 : 1000
        onTriggered: {
            if (w.at === 0 && !(menu.item && w.row(w.play.row))) return
            if (w.at < w.steps.length) { w.steps[w.at++](); return }
            console.warn("RESULT " + JSON.stringify(w.out))
            running = false
            Qt.quit()
        }
    }
}
'''

# What the launcher's pages listen to: each changing() and each value set after it, in order
STATES = '''import QtQuick
import Quickshell
FloatingWindow {
    id: w
    property var said: []
    function note(what) { w.said.push(what) }
    SoundState {
        id: snd
        levels: true
        onChanging: w.note("changing")
        onVolumeChanged: w.note("volume"); onMutedChanged: w.note("muted")
        onSinksChanged: w.note("sinks"); onSourcesChanged: w.note("sources")
    }
    function write(file, text) { Quickshell.execDetached(["sh", "-c", 'printf %s "$2" > "$HOME/$1.new"; mv "$HOME/$1.new" "$HOME/$1"', "_", file, text]) }
    property var out: ({})
    property int at: 0
    property var steps: [
        () => { said = []; write("volume", "Volume: 0.60 [MUTED]") },
        () => {}, () => { out.level = said; said = []; write("dump", Quickshell.env("DUMP3")) },
        () => {}, () => { out.headset = said; out.sinks = snd.sinks.length; console.warn("RESULT " + JSON.stringify(out)); Qt.quit() },
    ]
    Timer { running: true; repeat: true; interval: 1500; onTriggered: if (w.at < w.steps.length) w.steps[w.at++]() }
}
'''


def start(tmp, menu):
    home, run = Path(tmp) / menu, Path(tmp) / (menu + "-run")
    for name, text in FAKES.items():
        p = home / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("#!/bin/bash\n" + text + "\n")
        p.chmod(0o755)
    for name, text in DATA.items():
        (home / name).write_text(text)
    run.mkdir(mode=0o700)
    env = dict(os.environ, HOME=str(home), PATH=f"{home}/bin:{os.environ['PATH']}", XDG_RUNTIME_DIR=str(run), MENU=menu,
               DUMP2=dump("usb"), DUMP3=dump("speakers", headset=True), QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
    env.pop("WAYLAND_DISPLAY", None)
    return subprocess.Popen(["qs", "-p", str(Path(tmp) / "app" / ("states.qml" if menu == "states" else "shell.qml"))], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MenuPolls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r, cls.calls = {}, {}
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            (app / "kit").mkdir(parents=True)
            (app / "prefs").mkdir()
            for d in (HERE, HERE / "kit", HERE / "prefs"):
                for f in d.iterdir():
                    if f.is_file() and f.suffix in (".qml", ".js", "") and f.name not in ("shell.qml", "AppImagePreview.qml"):
                        (app / f.relative_to(HERE)).symlink_to(f)
            (app / "kit/AppImagePreview.qml").write_text(PREVIEW)
            (app / "shell.qml").write_text(SHELL)
            (app / "states.qml").write_text(STATES)
            runs = {menu: start(tmp, menu) for menu in ("VolumeMenu", "BluetoothMenu", "WifiMenu", "states")}   # side by side: each waits for its polls
            for menu, p in runs.items():
                try:
                    said = p.communicate(timeout=60)[0]
                except subprocess.TimeoutExpired:
                    p.kill()
                    said = p.communicate()[0]
                found = re.search(r"RESULT (\{.*\})", said)
                if not found:
                    raise AssertionError(f"{menu} didn't run:\n" + said[-4000:])
                cls.r[menu] = json.loads(found.group(1))
                calls = Path(tmp) / menu / "calls"
                cls.calls[menu] = calls.read_text().splitlines() if calls.exists() else []

    def test_rows_and_the_keys_selection_stay_when_nothing_changed(self):
        for menu in ("VolumeMenu", "BluetoothMenu", "WifiMenu"):
            self.assertTrue(self.r[menu]["kept"], menu)

    def test_one_read_says_once_that_it_changes(self):
        """The launcher keeps its selection at changing(): a second one, after the first value's new rows, kept the top row"""
        r = self.r["states"]
        self.assertEqual(r["sinks"], 3)
        self.assertEqual([w for w in r["headset"] if w in ("changing", "sinks", "sources")], ["changing", "sinks", "sources"])
        # The microphone's level is the same stand-in's, a read of its own: its changing() comes before or after these
        level = " ".join(r["level"])
        self.assertIn("changing volume muted", level)

    def test_a_change_shows(self):
        on = lambda menu, key: [name for name, checked, _ in self.r[menu][key] if checked]
        self.assertEqual(on("VolumeMenu", "first"), ["MacBook Pro Speakers", "MacBook Pro Microphone"])
        self.assertEqual(on("VolumeMenu", "changed"), ["Scarlett", "MacBook Pro Microphone"])
        self.assertEqual(on("BluetoothMenu", "first"), ["My Headphones"])
        self.assertEqual(sorted(on("BluetoothMenu", "changed")), ["My Headphones", "Old Speaker"])
        self.assertEqual([r[0] for r in self.r["WifiMenu"]["changed"]], ["Home", "Open one", "New one"])

    def test_the_sound_menu_reads_pipewire_once_a_second(self):
        n = self.calls["VolumeMenu"].count("dump")
        self.assertGreaterEqual(n, 8)
        self.assertLessEqual(n, 14, "about 11 s: one read a second, not one for each list")

    def test_a_failed_connect_says_why(self):
        self.assertEqual(self.calls["WifiMenu"], ["wifi-saved connect Open one"])
        self.assertEqual(self.r["WifiMenu"]["error"], ["no luck"])

    def test_a_radio_that_does_not_turn_says_why(self):
        self.assertEqual(self.calls["BluetoothMenu"], ["bt-control power off"])
        self.assertEqual(self.r["BluetoothMenu"]["error"], ["Bluetooth is off by a hardware switch"])


if __name__ == "__main__":
    unittest.main()
