#!/usr/bin/env python3
"""The launcher's Home takes its rooms from the Home app when it is installed (#5092): the app's rooms in its order and
under its headings, each room's devices as its page shows them (its sections, or its lights), an Open Home row, and
nothing the page doesn't show. Without the app, or before it has saved its rooms, the rooms stay Home Assistant's
areas, as before. A change to the layout shows without a restart.

HomeLevels.qml and HomeAppLayout.qml run in Quickshell (offscreen) with the real NdSettings.qml in a throwaway HOME,
and stand-ins for Home (made-up states), Plugins and Theme."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

STATES = [
    {"id": "light.olohuone_katto", "name": "Olohuone Katto", "domain": "light", "state": "on", "on": True,
     "area": "Olohuone", "fav": True, "detail": "80 %", "dimmable": True, "bright": 0.8},
    {"id": "light.lukulamppu", "name": "Lukulamppu", "domain": "light", "state": "off", "on": False,
     "area": "Olohuone", "fav": False, "detail": "off", "dimmable": True, "bright": 0},
    {"id": "light.keittio", "name": "Keittiö", "domain": "light", "state": "on", "on": True,
     "area": "Keittiö", "fav": False, "detail": "on", "dimmable": False, "bright": 0},
    {"id": "light.router_led", "name": "Router LED", "domain": "light", "state": "on", "on": True,
     "area": "", "fav": False, "detail": "on", "dimmable": False, "bright": 0},
    {"id": "switch.router", "name": "Router", "domain": "switch", "state": "on", "on": True,
     "area": "", "fav": True, "detail": "on", "dimmable": False, "bright": 0},
    {"id": "scene.ilta", "name": "Ilta", "domain": "scene", "state": "", "on": False,
     "area": "", "fav": False, "detail": "", "dimmable": False, "bright": 0},
    {"id": "lock.ovi", "name": "Ovi", "domain": "lock", "state": "locked", "on": False,
     "area": "Eteinen", "fav": False, "detail": "locked", "dimmable": False, "bright": 0},
]

HOME_STUB = """pragma Singleton
import QtQuick
QtObject {
    property bool configured: true
    property bool loaded: true
    property string error: ""
    property var states: %s
    property var hidden: ["automation", "button", "input_button"]
    readonly property var shown: states.filter(e => hidden.indexOf(e.domain) < 0)
    readonly property var favorites: states.filter(e => e.fav)
    readonly property var kinds: []
    readonly property var sectionNames: ({ light: "Lights", lock: "Locks", scene: "Scenes" })
    signal changing()
    function check() {}
    function refresh() {}
    function isOn(e) { return e.on }
    function canToggle(e) { return ["scene", "script", "automation", "button", "input_button"].indexOf(e.domain) < 0 }
    function asksFirst(e) { return e.domain === "lock" ? "unlock" : "" }
    function bright(e) { return e.on ? e.bright : 0 }
    function detail(e) { return e.detail }
    function icon(e) { return e.domain }
    function kindIcon(d) { return d }
}
""" % json.dumps(STATES)

PLUGINS_STUB = """pragma Singleton
import QtQuick
import Quickshell
Singleton { property var ids: %s; function has(id) { return ids.indexOf(id) >= 0 } }
"""

THEME_STUB = """pragma Singleton
import QtQuick
import Quickshell
Singleton { property color caution: "yellow" }
"""

# Each step's rows, without what is the same in every row (the state object, the switch's look)
RUNNER = """
import QtQuick
import Quickshell
import Quickshell.Io
ShellRoot {
    HomeLevels {
        id: lv
        launcher: QtObject {
            property var results: []; property int selIndex: 0; property string armed: ""; property bool open: false
            property string level: "home"
            function go(l) { level = l }
            function keepSelection() {}
        }
    }
    function brief(r) { return { kind: r.kind, name: r.name, glyph: r.glyph, tint: r.glyphColor, summary: r.summary, id: r.ent ? r.ent.id : undefined } }
    function say(what, rows) {
        const list = Array.isArray(rows) ? rows : rows.all.map(x => x.item)
        console.warn("STEP " + what + " " + JSON.stringify(list.map(brief)))
    }
    function roomNamed(n) { return lv.items("home", "").find(r => r.kind === "haroom" && r.name === n) }
    Timer {
        running: true; interval: 1500
        onTriggered: {
            say("home", lv.items("home", ""))
            say("search", lv.items("home", "o"))
            say("root", lv.rootRows().map(x => x.item))
            console.warn("STEP words " + JSON.stringify([lv.rootRows()[0].extra, lv.items("home", "o").all[0].extra]))
            say("footer", [{ kind: "note", name: lv.footer("home", "") }])
            for (const n of %(rooms)s) {
                const r = roomNamed(n)
                if (!r) { console.warn("STEP room:" + n + " null"); continue }
                lv.activate(r)
                say("room:" + n, lv.items("homeroom", ""))
            }
            const open = lv.items("home", "").find(r => r.haApp)
            console.warn("STEP open " + JSON.stringify(open ? open.cmd : null))
            change.running = true
        }
    }
    // The app (or Claude's home_layout_set) changes the layout meanwhile
    Process {
        id: change
        command: ["sh", "-c", 'f="$1/.config/nightdrive/settings/home.json"; [ -f "$f.next" ] && mv "$f.next" "$f"; true', "_", Quickshell.env("HOME")]
    }
    Timer { running: true; interval: 4000; onTriggered: { say("changed", lv.items("home", "")); Qt.quit() } }
}
"""

APP_ROOMS = [
    {"id": "r1", "name": "Keittiö", "glyph": "cooking-pot", "colour": "teal", "lights": [{"id": "light.keittio"}]},
    {"id": "r2", "name": "Olohuone", "glyph": "sofa", "colour": "neon", "group": "Alakerta",
     "lights": [{"id": "light.olohuone_katto"}, {"id": "light.lukulamppu", "name": "Lukuvalo"}],
     "sections": [
         {"id": "s1", "title": "Valot", "blocks": [
             {"id": "b1", "type": "light", "entity": "light.olohuone_katto"},
             {"id": "b2", "type": "lights", "name": "Kaikki"}]},           # the page's lights: Katto again, Lukuvalo
         {"id": "s2", "title": "Illat", "blocks": [
             {"id": "b3", "type": "button", "entity": "scene.ilta", "name": "Iltavalot"},
             {"id": "b4", "type": "sensor", "entity": "sensor.lampo"},     # not in the states: stays the app's
             # what the window shows as "Needs a newer Home": an unknown type, an entity its type doesn't take
             {"id": "b5", "type": "gauge", "entity": "light.router_led"},
             {"id": "b6", "type": "light", "entity": "lock.ovi"},
             {"id": "b7", "type": "lights", "entities": ["light.router_led", "lock.ovi"]}]}]},
    {"id": "r3", "name": "Eteinen", "glyph": "door-open", "group": "Alakerta", "lights": []},
]


def run(installed, home_json, rooms=(), later=None):
    with tempfile.TemporaryDirectory() as tmp:
        home, shell = Path(tmp) / "home", Path(tmp) / "shell"
        scripts, settings = home / ".config/hypr/scripts", home / ".config/nightdrive/settings"
        for d in (scripts, shell, settings):
            d.mkdir(parents=True)
        for f in ("ndsettings.py", "ndsettings_legacy.py", "ndsettings_region.py", "ndsettings_apply.py"):
            (scripts / f).symlink_to(HERE.parent / "hypr/scripts" / f)
        if home_json is not None:
            (settings / "home.json").write_text(json.dumps(home_json, indent=2) + "\n")
        if later is not None:
            (settings / "home.json.next").write_text(json.dumps(later, indent=2) + "\n")
        for f in ("HomeLevels.qml", "HomeAppLayout.qml", "NdSettings.qml"):
            shutil.copy(HERE / f, shell / f)
        (shell / "kit").mkdir()
        shutil.copy(HERE / "kit/palette.json", shell / "kit")
        (shell / "Home.qml").write_text(HOME_STUB)
        (shell / "Plugins.qml").write_text(PLUGINS_STUB % json.dumps(installed))
        (shell / "Theme.qml").write_text(THEME_STUB)
        (shell / "qmldir").write_text("singleton Home 1.0 Home.qml\nsingleton Plugins 1.0 Plugins.qml\n"
                                      "singleton Theme 1.0 Theme.qml\nNdSettings 1.0 NdSettings.qml\n"
                                      "HomeAppLayout 1.0 HomeAppLayout.qml\nHomeLevels 1.0 HomeLevels.qml\n")
        (shell / "shell.qml").write_text(RUNNER % {"rooms": json.dumps(list(rooms))})
        env = {k: v for k, v in os.environ.items()
               if k == "XDG_RUNTIME_DIR" or not k.startswith(("XDG_", "WAYLAND_", "HYPRLAND_", "DBUS_"))}
        env.update(HOME=str(home), QT_QPA_PLATFORM="offscreen", NIGHTDRIVE_HOST="box", NO_COLOR="1")
        out = subprocess.run(["qs", "-p", str(shell / "shell.qml")], env=env, capture_output=True, text=True, timeout=60)
        steps = {}
        for line in (out.stdout + out.stderr).splitlines():
            if "STEP " in line:
                what, _, values = line.split("STEP ", 1)[1].partition(" ")
                steps[what] = json.loads(values)
        if "changed" not in steps:
            raise AssertionError("HomeLevels didn't run:\n" + out.stdout + out.stderr)
        return steps


def names(rows):
    return [(r["kind"], r["name"]) for r in rows]


# Home Assistant's areas, as the launcher has shown them all along
HA_HOME = [("header", "Pinned"), ("haent", "Olohuone Katto"), ("haent", "Router"), ("header", "Rooms"), ("haroom", "Eteinen"),
           ("haroom", "Keittiö"), ("haroom", "Olohuone"), ("haroom", "Scenes"), ("haroom", "Other devices")]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class WithoutTheApp(unittest.TestCase):
    def test_not_installed_keeps_the_areas_whatever_home_json_holds(self):
        steps = run(["home-assistant"], {"rooms": APP_ROOMS, "favorites": []}, ["Olohuone"])
        self.assertEqual(names(steps["home"]), HA_HOME)
        self.assertEqual([r.get("id") for r in steps["room:Olohuone"]], ["light.olohuone_katto", "light.lukulamppu"])
        self.assertIsNone(steps["open"])
        self.assertEqual(steps["words"], ["room home", "room"])

    def test_installed_without_saved_rooms_keeps_the_areas(self):
        steps = run(["home-assistant", "home"], {"favorites": []}, later={"rooms": APP_ROOMS})
        self.assertEqual(names(steps["home"]), HA_HOME)
        # once the app saves them, the next look has its rooms
        self.assertEqual(names(steps["changed"])[3:], [("header", "Groups"), ("haroom", "Keittiö"), ("header", "Alakerta"),
                         ("haroom", "Olohuone"), ("haroom", "Eteinen"), ("action", "Open Home")])


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class FromTheApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        later = {"rooms": [APP_ROOMS[1], APP_ROOMS[0]]}            # Olohuone moved first
        cls.steps = run(["home-assistant", "home"], {"rooms": APP_ROOMS}, ["Olohuone", "Keittiö", "Eteinen"], later)

    def test_rooms_in_the_apps_order_under_its_headings_and_open_home(self):
        self.assertEqual(names(self.steps["home"]), [
            ("header", "Pinned"), ("haent", "Olohuone Katto"), ("haent", "Router"), ("header", "Groups"), ("haroom", "Keittiö"),
            ("header", "Alakerta"), ("haroom", "Olohuone"), ("haroom", "Eteinen"), ("action", "Open Home")])
        rooms = {r["name"]: r for r in self.steps["home"] if r["kind"] == "haroom"}
        self.assertEqual(rooms["Olohuone"]["glyph"], "sofa")
        # The app's colour by its name (#5127); one the palette doesn't have is none
        self.assertEqual([rooms[n].get("tint") for n in ("Keittiö", "Olohuone", "Eteinen")], ["#7ae2de", None, None])
        self.assertEqual(rooms["Olohuone"]["summary"], "1 on · 3 devices")
        self.assertEqual(rooms["Eteinen"]["summary"], "0 devices")

    def test_a_room_is_its_page_by_sections_with_the_apps_names(self):
        self.assertEqual(names(self.steps["room:Olohuone"]), [
            ("header", "Valot"), ("haent", "Katto"), ("haent", "Lukuvalo"), ("header", "Illat"), ("haent", "Iltavalot")])
        self.assertEqual(names(self.steps["room:Keittiö"]), [("haent", "Keittiö")])

    def test_what_the_layout_doesnt_show_isnt_listed(self):
        ids = {r["id"] for r in self.steps["search"] if r.get("id")}
        self.assertNotIn("light.router_led", ids)
        self.assertNotIn("lock.ovi", ids)               # an HA area of its own, but the app's Eteinen has nothing
        self.assertEqual(names(self.steps["room:Eteinen"]), [("hint", "No devices in Eteinen")])
        root = {r["id"] for r in self.steps["root"] if r.get("id")}
        self.assertEqual(root, {"light.olohuone_katto", "light.lukulamppu", "light.keittio", "scene.ilta", "switch.router"})

    def test_a_pinned_device_on_no_page_is_still_found(self):
        self.assertIn("switch.router", {r.get("id") for r in self.steps["search"]})

    def test_a_search_finds_them_by_the_apps_word(self):
        self.assertEqual(self.steps["words"], ["room group home", "room group"])      # #5126

    def test_open_home_starts_the_app(self):
        self.assertTrue(self.steps["open"][0].endswith("/.local/bin/nighthome"))

    def test_a_layout_change_shows_without_a_restart(self):
        self.assertEqual(names(self.steps["changed"])[3:], [
            ("header", "Alakerta"), ("haroom", "Olohuone"), ("header", "Groups"), ("haroom", "Keittiö"), ("action", "Open Home")])


if __name__ == "__main__":
    unittest.main()
