#!/usr/bin/env python3
"""What the launcher does when its rows change without the user (LauncherRows.qml, #6380).

Browsing Apps jumped back to its first row whenever any file was made in the home folder, which a Claude session does
all the time: Quickshell then reads the .desktop files again, and an app found in two folders gets a new entry object,
so the rows were no longer the same and the list started over. The first test does just that, with the real
InstalledApps and list. The others change the rows by hand: the selection stays on its row and the view in place, a row
that is gone gives the selection to the nearest, rows that say the same aren't drawn again, a half-typed field is
neither lost nor saved; and typing or another level still starts the list over.

LauncherRow and the launcher's window need the desktop, so a plain row and a stand-in launcher take their place."""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

SHELL = r'''
import QtQuick
import Quickshell
import Quickshell.Io
import "prefs"
ShellRoot {
    InstalledApps { id: installed }
    FloatingWindow {
        id: win
        implicitWidth: 600; implicitHeight: 500
        // Only what the rows and the list need of the launcher
        QtObject {
            id: fake
            property string level: "root"
            property string query: ""
            property bool holdIndex: false
            property bool chosen: false
            property int fieldAt: -1
            readonly property var fieldRow: { const r = results[list.currentIndex]; return r && r.field === true ? r : null }
            property var saved: []
            property int made: 0
            readonly property var results: rowsPart.rows
            readonly property var rowModel: rowsPart.model
            readonly property bool rowsSettling: rowsPart.settling
            property bool grid: false
            property var detail: null
            property int maxRows: 6; property int rowHeight: 50; property int rowGap: 2; property int listRoom: 400
            property int fontSize: 16; property int fontWeight: 400; property int iconSize: 24
            property var given: []
            function freshRows() {
                if (level === "apps") return installed.entries.map(e => ({ kind: "app", name: e.name, entry: e, shown: true }))
                    .sort((a, b) => a.name.localeCompare(b.name))
                if (level === "other") return given.slice(1)
                const q = query
                return level === "form" ? given : given.filter(r => r.name.indexOf(q) >= 0)
            }
            function fixedRow(it) { return it.kind === "header" || it.kind === "note" }
            function keySpaced(t) { return t }
            // Launcher.qml's own, less the file's commitField
            function leaveField() {
                if (fieldAt >= 0 && fieldAt !== list.currentIndex && query !== "") { saved = saved.concat(query); clearQuery() }
                const r = results[list.currentIndex]
                fieldAt = r && r.field === true ? list.currentIndex : -1
            }
            function clearQuery() { holdIndex = true; query = ""; holdIndex = false }
        }
        LauncherRows { id: rowsPart; launcher: fake; list: list }
        LauncherList { id: list; launcher: fake; width: 500 }
    }
    function row(n, more) { return Object.assign({ kind: "nav", name: "R" + n, target: "t" + n, cmd: ["a", n] }, more || {}) }
    function many(from, to) { const r = []; for (let i = from; i < to; i++) r.push(row(i)); return r }
    function at() { const r = fake.results[list.currentIndex]; return r ? r.name : "-" }
    function drawn() { let n = 0; for (const k of list.contentItem.children) if (k.modelData) n++; return n }
    function view() { list.forceLayout(); const v = rowsPart.view(); return v.top + "@" + v.offset }
    function say(name, value) { console.warn("SAID " + name + "=" + value) }
    // Selected row 20 of 40, the list scrolled so that row 18 is at its top
    function middle() {
        fake.level = "x"; fake.query = ""; fake.given = []; fake.given = many(0, 40)
        list.currentIndex = 20; list.positionViewAtIndex(18, ListView.Beginning); list.contentY += 7; list.forceLayout()
        fake.made = 0
    }

    function cases() {
        middle(); say("middle", at() + " " + view())
        fake.given = many(0, 40); say("same", at() + " " + view() + " made " + fake.made)
        fake.given = many(0, 40).map(r => r.name === "R20" ? Object.assign(r, { summary: "on" }) : r)
        say("changed", at() + " " + view() + " made " + fake.made + " shows " + list.currentItem.modelData.summary)
        middle(); fake.given = many(-3, 40); say("above", at() + " " + view())
        middle(); fake.given = many(5, 40); say("fewer", at() + " " + view())
        middle(); fake.given = many(0, 40).filter(r => r.name !== "R20"); say("gone", at() + " " + view())
        middle(); fake.given = many(0, 20); say("rest", at())
        middle(); fake.given = [row(30)].concat(many(0, 30), many(31, 40)); say("moved", at() + " " + view())
        const swap = (r, a, b) => { [r[a], r[b]] = [r[b], r[a]]; return r }
        middle(); fake.given = swap(many(0, 40), 20, 21); say("carried", at() + " " + list.currentIndex + " " + view())
        for (let n = 21; n < 30; n++) fake.given = swap(fake.given.slice(), n, n + 1)
        list.forceLayout(); const c = list.itemAtIndex(30)
        say("carriedfar", at() + " " + list.currentIndex + " in sight " + (c.y >= list.contentY && c.y + c.height <= list.contentY + list.height))
        middle(); list.currentIndex = 2; list.positionViewAtIndex(18, ListView.Beginning); fake.given = many(-3, 40); say("scrolled", at() + " " + view())
        // A renamed row that has an id is the same row
        fake.given = [row(0), { kind: "d", id: 7, name: "off" }, row(1)]; list.currentIndex = 1
        fake.given = [row(5), row(0), { kind: "d", id: 7, name: "on" }, row(1)]; say("renamed", at())
        // Two rows alike are two rows
        fake.given = [row(0), row(1), row(1), row(2)]; list.currentIndex = 3
        fake.given = [row(9), row(0), row(1), row(1), row(2)]; say("twins", at() + " " + list.count)

        // Rows loading in: the hint goes, and what comes above a list still at its top is seen
        fake.level = "load"; fake.given = [{ kind: "hint", name: "Loading" }]; list.currentIndex = 0
        fake.given = [{ kind: "header", name: "H" }].concat(many(10, 40)); say("loaded", at())
        fake.given = [{ kind: "header", name: "G" }].concat(many(0, 5), [{ kind: "header", name: "H" }], many(10, 40)); list.forceLayout(); const f = list.currentItem
        say("filled", at() + (f.y >= list.contentY && f.y + f.height <= list.contentY + list.height ? " in sight" : " out of sight"))
        fake.given = [{ kind: "header", name: "G" }]; say("onlyhead", list.currentIndex)
        fake.given = []; say("empty", list.count + " " + list.currentIndex)
        fake.given = many(0, 3); say("again", at())
        // The first row, picked or not, is a row like the others
        fake.level = "firsts"; fake.given = [{ kind: "header", name: "H" }].concat(many(1, 5)); list.currentIndex = 1
        fake.given = [{ kind: "header", name: "H" }, row(9)].concat(many(1, 5)); say("first", at())
        // Two of one name are two, wherever they are: a lamp in each room, a scale on each display
        const lamp = id => ({ kind: "haent", name: "Ceiling", ent: { id: id } })
        fake.given = [lamp("a"), row(1)]; list.currentIndex = 0; fake.given = [lamp("b"), lamp("a"), row(1)]; say("lamp", fake.results[list.currentIndex].ent.id)
        const scale = o => ({ kind: "scale", name: "1x", value: 1, output: o })
        fake.given = [scale("A"), row(1)]; list.currentIndex = 0; fake.given = [scale("B"), scale("A"), row(1)]; say("scale", fake.results[list.currentIndex].output)
        // A search's late hits: the best one while the user hasn't picked, else the picked one
        fake.level = "x"; fake.given = many(20, 30); fake.query = "R2"; list.currentIndex = 0; fake.given = [row(200)].concat(many(20, 30)); say("best", at())
        fake.chosen = true; fake.given = [row(201)].concat(fake.given); say("picked", at()); fake.chosen = false
        // Typed on with the same hits, scrolled by the wheel: from the top
        fake.level = "x"; fake.query = ""; fake.given = many(0, 40); list.currentIndex = 0; list.positionViewAtIndex(25, ListView.Beginning)
        fake.query = "R"; say("samehits", at() + " " + view())

        // The user's own: from the top
        middle(); fake.query = "3"; say("typed", at() + " " + list.count + " " + list.currentIndex)
        middle(); fake.level = "other"; say("level", at() + " " + list.currentIndex); fake.level = "root"
        fake.given = many(0, 30); list.currentIndex = 9; fake.query = "R1"; say("another", list.currentIndex)

        // A form's field, half typed in
        fake.level = "form"; fake.query = ""; fake.given = [row(1), row(2), { kind: "f", key: "w", name: "Width", field: true }, row(3)]
        list.currentIndex = 2; fake.query = "12"; say("field", at() + " " + fake.fieldAt)
        fake.given = [row(0), row(1), row(2), { kind: "f", key: "w", name: "Width", field: true, summary: "9" }, row(3)]
        say("fieldmoved", at() + " " + fake.fieldAt + " " + fake.query + " saved " + fake.saved.length)
        fake.given = [row(0), row(1), row(2), row(3)]
        say("fieldgone", at() + " " + fake.fieldAt + " saved " + fake.saved.length)
        Qt.callLater(rest)
    }
    function rest() {
        say("fieldtext", "'" + fake.query + "'")
        fake.given = [row(1), { kind: "f", key: "w", name: "Width", field: true }, row(3)]
        list.currentIndex = 1; fake.query = "12"; fake.leaveField(); list.currentIndex = 2
        say("fieldleft", fake.saved.join() + " '" + fake.query + "'")

        // Thousands of rows (Emoji): a change in one
        const big = many(0, 4000)
        fake.level = "big"; fake.given = big; list.currentIndex = 3000
        const t = Date.now(); fake.given = many(0, 4000).map((r, i) => i === 10 ? Object.assign(r, { summary: "x" }) : r)
        say("big", at()); console.warn("4000 rows followed in", Date.now() - t, "ms")
        const u = Date.now(); fake.query = "R39"; console.warn("4000 rows searched in", Date.now() - u, "ms")
    }

    Process { id: touch; command: ["sh", "-c", "mkdir \"$HOME/.any\" && rmdir \"$HOME/.any\""] }
    Process { id: add; command: ["sh", "-c", "sed 's/App 30/App 11b/' \"$HOME/.local/share/applications/app30.desktop\" > \"$HOME/.local/share/applications/new.desktop\""] }
    Process { id: del; command: ["sh", "-c", "rm \"$HOME/.local/share/applications/new.desktop\""] }
    property int reads: 0
    property int step: 0
    property int seen: 0
    Connections { target: DesktopEntries; function onApplicationsChanged() { reads++ } }
    // The next step once the last one's reading of the .desktop files has come, and its rows are there
    Timer {
        running: true; interval: 100; repeat: true
        property int waited: 0
        property int last: -1
        property int still: 0
        onTriggered: {
            if (++waited > 300) { console.warn("GAVE UP at step", step); Qt.quit(); return }
            if (step > 0 && reads === seen) return
            seen = reads
            if (step === 0) {
                if (waited === 1) { cases(); return }          // rest() comes after it
                if (fake.level !== "apps") {
                    fake.level = "apps"
                    list.currentIndex = 20; list.positionViewAtIndex(18, ListView.Beginning); list.forceLayout()
                }
                // The list makes the rows just out of sight a little later (its cacheBuffer): those first, then the count
                if (fake.made !== last) { last = fake.made; still = 0; return }
                if (++still < 3) return
                say("apps", at() + " " + view()); fake.made = 0; touch.running = true
            } else if (step === 1) { say("rescan", at() + " " + view() + " made " + fake.made); add.running = true }
            else if (step === 2) { say("added", at() + " " + view() + " " + list.count); del.running = true }
            else { say("removed", at() + " " + view() + " " + list.count); console.warn("RESULT"); Qt.quit() }
            step++
        }
    }
}
'''

ROW = r'''
import QtQuick
Item {
    property var launcher: null
    required property var modelData
    required property int index
    width: 100; height: 50
    Component.onCompleted: launcher.made++
}
'''

NEEDS = ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml", "LauncherList.qml", "LauncherRows.qml", "LauncherRows.js",
         "Sh.qml", "hidden-apps.sh", "missing-apps.sh")


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class LauncherRowsKeep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "shell"
            home = Path(tmp) / "home"
            own, system = home / ".local/share/applications", Path(tmp) / "sys/applications"
            for p in (d / "prefs", own, system):
                p.mkdir(parents=True)
            for i in range(10, 50):
                (system / f"app{i}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=App {i}\nExec=true\n")
            shutil.copy(system / "app30.desktop", own)          # the user's own copy of an app: a new entry on each reading
            for name in NEEDS:
                (d / name).symlink_to(HERE / name)
            (d / "prefs/InstalledApps.qml").write_text((HERE / "prefs/InstalledApps.qml").read_text())
            (d / "shell.qml").write_text(SHELL)
            (d / "LauncherRow.qml").write_text(ROW)
            env = dict(os.environ, HOME=str(home), XDG_DATA_HOME="", XDG_DATA_DIRS=str(system.parent),
                       QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(d)], env=env, capture_output=True, text=True, timeout=120)
        cls.log = run.stdout + run.stderr
        cls.said = dict(re.findall(r"SAID (\w+)=(.*)", cls.log))
        if "RESULT" not in cls.log:
            raise AssertionError("the rows didn't run to the end:\n" + cls.log[-4000:])

    def says(self, **want):
        for name, value in want.items():
            with self.subTest(name):
                self.assertEqual(self.said.get(name), value)

    def test_a_file_in_the_home_folder_moves_nothing(self):
        self.says(apps="App 30 app:app28@0", rescan="App 30 app:app28@0 made 0")

    def test_an_app_comes_and_goes(self):
        self.says(added="App 30 app:app28@0 41", removed="App 30 app:app28@0 40")

    def test_the_selection_and_the_view_stay(self):
        self.says(middle="R20 nav:t18:R18@-7", same="R20 nav:t18:R18@-7 made 0", changed="R20 nav:t18:R18@-7 made 0 shows on",
                  above="R20 nav:t18:R18@-7", fewer="R20 nav:t18:R18@-7", moved="R20 nav:t18:R18@-7",
                  scrolled="R2 nav:t18:R18@0", renamed="on", carried="R20 21 nav:t18:R18@-7", carriedfar="R20 30 in sight true", twins="R2 5")

    def test_a_row_that_is_gone_gives_the_nearest(self):
        self.says(gone="R21 nav:t18:R18@-7", rest="R19")

    def test_rows_that_load_in(self):
        self.says(loaded="R10", filled="R10 in sight", onlyhead="0", empty="0 -1", again="R0")

    def test_the_first_row_and_rows_named_alike(self):
        self.says(first="R1", lamp="a", scale="A")

    def test_a_searchs_late_hits(self):
        self.says(best="R200", picked="R200", samehits="R0 nav:t0:R0@0")

    def test_typing_and_another_level_start_over(self):
        self.says(typed="R3 13 0", level="R1 0", another="0")

    def test_a_half_typed_field(self):
        self.says(field="Width 2", fieldmoved="Width 3 12 saved 0", fieldgone="R3 -1 saved 0", fieldtext="''", fieldleft="12 ''")

    def test_thousands_of_rows(self):
        self.says(big="R3000")

    def test_no_errors(self):
        self.assertEqual([line for line in self.log.splitlines() if re.search(r"TypeError|ReferenceError|Binding loop", line)], [])


if __name__ == "__main__":
    unittest.main()
