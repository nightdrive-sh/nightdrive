#!/usr/bin/env python3
"""The keys and shapes of an app's settings (AppSettings and its rows, #6269): `.github/ci/check.py --test
config/quickshell/kit/appsettings_test.py`. In Quickshell offscreen, a made-up app with each kind of row, on one page and on several."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1000; implicitHeight: 700
        AppLook { id: look }
        TestEvent { id: events }
        property bool on: false
        property string size: "a"
        property string many: "2"
        property string name: "old"
        property int pressed: 0
        property int closed: 0
        property bool extra: true
        property var log: []
        component Kinds: AppSettingsSection {
            property alias choice: choice
            property alias menu: menu
            property alias field: field
            property alias two: two
            c: look; title: "Kinds"
            AppSettingsRow { c: look; title: "Nothing to change"; note: "It is passed by" }
            AppSettingsRow { c: look; title: "Switch"; AppSettingsSwitch { c: look; on: win.on; onToggled: win.on = !win.on } }
            AppSettingsRow {
                id: two
                c: look; title: "Two"
                AppSettingsChoice { id: choice; c: look; value: win.size; options: [{ id: "a", name: "Normal" }, { id: "b", name: "Compact" }]; onChosen: id => win.size = id }
            }
            AppSettingsRow {
                c: look; title: "Four"
                AppSettingsChoice { id: menu; c: look; value: win.many; options: ["1", "2", "3", "4"].map(n => ({ id: n, name: "Option " + n })); onChosen: id => win.many = id }
            }
            AppSettingsRow { visible: win.extra; c: look; title: "Button"; AppButton { c: look; label: "Do"; onClicked: win.pressed++ } }
            AppSettingsRow { c: look; title: "Field"; below: AppSettingsField { id: field; c: look; value: win.name; valid: text !== ""; onSaved: text => win.name = text } }
        }
        AppSettings {
            id: one
            visible: false; c: look
            onCloseAsked: { win.closed++; visible = false }
            Kinds { id: kinds }
        }
        AppSettings {
            id: several
            visible: false; c: look
            pages: [{ id: "first", name: "First", glyph: "cloud" }, { id: "second", name: "Second", glyph: "cloud" }, { id: "third", name: "Third", glyph: "cloud" }]
            onPicked: id => page = id
            onCloseAsked: visible = false
            keys: e => { if (e.text !== "l") return false; win.log.push("l"); return true }
            Kinds { id: inner; visible: several.page === "first" }
            AppSettingsNumbers { visible: several.page === "second"; c: look; tiles: ["first", "third"].map(p => ({ glyph: "cloud", name: p, number: "1", unit: "", note: "", page: p })); onPicked: p => several.page = p }
            Column {
                visible: several.page === "third"
                width: parent.width
                Repeater { model: 12; AppSettingsPick { required property int index; c: look; title: "Pick " + index; note: "Of twelve"; picked: win.many === "p" + index; onClicked: win.many = "p" + index } }
            }
        }
        Window { id: other; width: 200; height: 100 }
        readonly property var named: ({ Down: Qt.Key_Down, Up: Qt.Key_Up, Left: Qt.Key_Left, Right: Qt.Key_Right, Tab: Qt.Key_Tab, Return: Qt.Key_Return, Escape: Qt.Key_Escape, Space: Qt.Key_Space, End: Qt.Key_End, Home: Qt.Key_Home })
        function keys(...all) { for (const k of all) named[k] ? events.keyClick(named[k], Qt.NoModifier, -1) : events.keyClickChar(k, Qt.NoModifier, -1) }
        function title(panel) { return panel.stop ? panel.stop.title || "numbers" : "" }
        function box(panel) { return { w: panel.box.width, h: panel.box.height } }
        readonly property var steps: [
            ["opens on the first row it can change", () => { one.visible = true }, () => [title(one), one.aside, box(one)]],
            ["switch", () => keys("Return"), () => win.on],
            ["space", () => keys("Space"), () => win.on],
            ["choice", () => keys("Down", "Right"), () => [title(one), win.size]],
            ["stops at the last", () => keys("Right"), () => win.size],
            ["back", () => keys("Left"), () => win.size],
            ["the next", () => keys("Return"), () => win.size],
            ["menu's choice", () => keys("j", "Right"), () => [title(one), win.many]],
            ["menu", () => keys("Return"), () => one.activeFocus],
            ["menu's pick", () => keys("Down", "Return"), () => win.many],
            ["the keys are the rows' again", () => keys("Down"), () => title(one)],
            ["button", () => keys("Return"), () => win.pressed],
            ["a row gone", () => { win.extra = false }, () => title(one)],
            ["field", () => keys("Return", "n", "e", "w"), () => [win.name, !one.activeFocus]],
            ["saved", () => keys("Return"), () => [win.name, one.activeFocus]],
            ["taken back", () => keys("Return", "x", "Escape"), () => [win.name, one.activeFocus, win.closed]],
            ["another window", () => { keys("Return", "q"); other.visible = true; other.requestActivate() }, () => [win.name, kinds.field.text, kinds.field.input.activeFocus]],
            ["back in the field", () => { other.visible = false; one.Window.window.requestActivate() }, () => [win.name, kinds.field.input.activeFocus]],
            ["and taken back", () => keys("Escape"), () => [win.name, kinds.field.text, one.activeFocus]],
            ["left", () => keys("Return", "z", "Up"), () => [win.name, title(one)]],
            ["tab stays", () => keys("Tab"), () => one.aside],
            ["home", () => keys("Home"), () => title(one)],
            ["closed", () => keys("Escape"), () => [win.closed, one.visible]],
            ["pages", () => { several.visible = true }, () => [several.page, title(several), several.aside, box(several)]],
            ["to the sidebar", () => keys("Tab", "Down"), () => [several.page, several.aside]],
            ["and back", () => keys("Tab"), () => [title(several), several.aside]],
            ["numbers", () => keys("Right", "Return"), () => several.page],
            ["a long page", () => keys("End"), () => { const y = several.stop.mapToItem(several.box, 0, 0).y; return [title(several), y > 64 && y + several.stop.height <= several.box.height] }],
            ["left to the sidebar", () => keys("Left"), () => several.aside],
            ["by its number", () => keys("Return", "1"), () => [several.page, several.aside, title(several)]],
            ["the page's own key first", () => keys("l"), () => [win.log.length, several.aside]],
            ["a click on a row", () => { several.aside = true; events.mouseClick(inner.two, 60, 12, Qt.LeftButton, Qt.NoModifier, -1) }, () => [title(several), several.aside]],
            ["a click in a field", () => { several.aside = true; events.mouseClick(inner.field.input, 5, 5, Qt.LeftButton, Qt.NoModifier, -1) }, () => [title(several), several.aside, several.activeFocus]],
            ["up from it", () => keys("Up"), () => [title(several), several.activeFocus]],
            ["narrow", () => { several.Window.window.width = 420 }, () => [several.narrow, box(several).w]],
            ["the tabs", () => keys("Tab", "Right"), () => [several.page, several.aside]],
            ["the rows", () => keys("Tab"), () => several.aside],
            ["under the words", () => { several.page = "first" }, () => inner.menu.mapToItem(several.box, 0, 0).x < 100]
        ]
        property int step: 0
        property var said: ({})
        // Each is looked at once the bindings and callLaters of the one before are done
        Timer {
            running: true; interval: 60; repeat: true
            property bool looking: false
            onTriggered: {
                const [name, act, look] = win.steps[win.step]
                if (looking) { win.said[name] = look(); win.step++ } else act()
                looking = !looking
                if (win.step < win.steps.length) return
                console.warn("RESULT" + JSON.stringify(win.said))
                Qt.quit()
            }
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AppSettings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d) / "app"
            app.mkdir()
            (app / "kit").symlink_to(HERE)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "Toggle.qml"):
                (app / name).symlink_to(HERE.parent / name)
            (app / "shell.qml").write_text(SHELL)
            env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY")}
            run = Path(d) / "run"
            run.mkdir(mode=0o700)
            env.update(QT_QPA_PLATFORM="offscreen", HOME=d, XDG_RUNTIME_DIR=str(run))
            r = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=120)
        cls.out = r.stdout + r.stderr
        line = next((x for x in cls.out.splitlines() if "RESULT" in x), None)
        cls.said = json.loads(line.split("RESULT", 1)[1].replace("\x1b[0m", "")) if line else {}

    def is_(self, **said):
        for name, value in said.items():
            name = name.replace("_", " ")
            with self.subTest(name):
                self.assertEqual(self.said.get(name), value, self.out[-3000:] if not self.said else "")

    def test_no_errors(self):
        self.assertNotRegex(self.out, r"(TypeError|ReferenceError|Binding loop|Unable to assign|is not defined)")

    def test_one_page(self):
        title, aside, box = self.said["opens on the first row it can change"]
        self.assertEqual((title, aside, box["w"]), ("Switch", False, 560))
        self.assertGreater(box["h"], 300)
        self.assertLess(box["h"], 560)

    def test_each_kind_of_row(self):
        self.is_(switch=True, space=False, choice=["Two", "b"], back="a", button=1, menu=False)
        self.is_(stops_at_the_last="b", the_next="b", field=["old", True], saved=["new", True], tab_stays=False, home="Switch", closed=[1, False])
        self.assertEqual(self.said["menu's choice"], ["Four", "3"])
        self.assertEqual(self.said["menu's pick"], "4")
        self.assertEqual(self.said["the keys are the rows' again"], "Button")
        self.assertEqual(self.said["a row gone"], "Field")
        self.assertEqual(self.said["taken back"], ["new", True, 0])
        self.assertEqual(self.said["left"], ["z", "Four"])

    def test_another_window_is_not_leaving_a_field(self):
        """Half a folder's path was saved as the user went to look the rest up (#6273)."""
        self.assertEqual(self.said["another window"], ["new", "q", False])
        self.is_(back_in_the_field=["new", True], and_taken_back=["new", "new", True])

    def test_several_pages(self):
        self.is_(pages=["first", "Switch", False, {"w": 860, "h": 500}], to_the_sidebar=["second", True], and_back=["numbers", False], numbers="third",
                 a_long_page=["Pick 11", True], left_to_the_sidebar=True, by_its_number=["first", False, "Switch"])
        self.assertEqual(self.said["the page's own key first"], [1, False])
        self.is_(a_click_on_a_row=["Two", False], a_click_in_a_field=["Field", False, False], up_from_it=["Four", True])

    def test_a_narrow_window(self):
        self.is_(narrow=[True, 396], the_tabs=["second", True], the_rows=False, under_the_words=True)


if __name__ == "__main__":
    unittest.main()
