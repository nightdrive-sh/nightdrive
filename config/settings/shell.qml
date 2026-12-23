import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Search.js" as Search
import "Rows.js" as Rows
import "prefs/Steps.js" as Steps

// Settings (#1833, docs/settings.md): the pages in the sidebar, the picked one's settings beside it, and a search over them
// all. The pages and their rows are pages/*.json, read by lib/pages.py; what a row shows and changes is its page's
// (Moved.qml). A setting whose page hasn't moved here from the launcher yet opens there. This file holds the window
// together: the page, the picked row, the keys.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}
        title: "Settings"
        implicitWidth: 960
        implicitHeight: 680
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c; compact: win.width < 900 }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        Pages {
            id: model
            onLoaded: {
                if (win.wanted) win.place(win.wanted.page, win.wanted.row)
                if (!page(win.page) && pages.length) win.page = pages[0].id
            }
            onErrorChanged: if (error !== "") toast.show(error, { danger: true })
        }
        readonly property int most: 760     // the rows' width: wider, a setting's name and its end would be far apart
        property string page: "appearance"
        property int index: 0
        readonly property var current: model.page(page)
        readonly property bool searching: search.text.trim() !== ""
        // A row's own page inside the page (Top bar's Items, Background), by the row's id; "" the page itself
        property string inner: ""
        readonly property var innerRow: inner && current ? current.rows.find(r => r.id === inner) || null : null
        readonly property bool grid: !!innerRow && !searching && Rows.control(innerRow, moved.controls)?.kind === "grid"
        Moved { id: moved; page: win.page; shows: win.visible }
        Connections {       // the pictures read: on the one in use, unless the keys have moved already
            target: moved.appearance.walls
            function onDone(first) { if (win.grid && win.index === 0) win.pick(Rows.at(win.shown, target.current)) }
        }

        readonly property var found: searching ? Search.find(model.pages, search.text) : !current ? []
            : grid ? tiles : innerRow ? Rows.inside(innerRow, moved.controls) : Rows.expand(current.rows, moved.controls)
        // Only a real change: the same rows again would draw each anew, and end a slider's drag
        property var shown: []
        onFoundChanged: {
            if (JSON.stringify(found) === JSON.stringify(shown)) return
            const on = shown[index]?.id
            shown = found
            // The pick stays on its row as rows come and go around it (an output found)
            const at = on && !searching ? Rows.find(shown, on) : -1        // one that went (a trashed picture): the next in its place
            index = at >= 0 ? at : Math.max(0, Math.min(shown.length - 1, index))
        }
        readonly property var tiles: [{ id: "", name: "Add…", glyph: "image-plus" }].concat(moved.appearance.walls.list
            .map(w => ({ id: w.path, name: w.name, thumb: w.thumb, own: w.own })))
        onSearchingChanged: index = 0

        // The page, with that row picked (its first one without): the sidebar, a hit, `settings NAME`
        function show(id, row) { search.text = ""; place(id, row) }
        // Asked for before the pages are read (`settings NAME` starting the window, a reload): then once they are
        property var wanted: null
        function place(id, row) {
            wanted = model.pages.length ? null : { page: id, row: row }
            inner = ""
            page = id
            index = row ? Rows.at(shown, row) : 0
            Qt.callLater(inSight)
        }
        function inSight() {
            if (grid) walls.positionViewAtIndex(index, GridView.Contain)
            else if (index) list.positionViewAtIndex(index, ListView.Contain)
            else list.positionViewAtBeginning()
        }
        function pick(i) { index = i; inSight() }
        // Into a row's own page, and back to the row
        function enter(row) {
            inner = row.id
            index = 0
            if (grid) moved.appearance.walls.read()
            Qt.callLater(() => { inSight(); keys.toList() })
        }
        function leave() {
            const from = inner
            inner = ""
            index = Rows.at(shown, from)
            Qt.callLater(() => { inSight(); keys.toList() })
        }

        function open(row) {
            if (!row) return
            if (searching) { show(row.page, row.row); keys.toList(true); return }
            if (grid) { row.id ? moved.appearance.walls.use(row.id) : moved.appearance.walls.add(true); return }
            const control = Rows.control(row, moved.controls)
            if (!control) { Quickshell.execDetached(row.run || ["qs", "ipc", "call", "launcher", "openLevel", row.level]); return }
            if (control.off) return
            switch (control.kind) {
            case "switch": control.set(!control.on); break
            case "check": if (!control.on) control.pick(); break
            case "slider": if (control.toggle) control.toggle(); break
            case "action": control.run(); break
            case "choice": menu.show(list.itemAtIndex(index).ground, row.id); break
            case "page": case "grid": enter(row)
            }
        }
        // ← → on a slider: a step down, up. false: the row isn't one
        function step(dir) {
            const row = shown[index], control = row && !searching && !grid ? Rows.control(row, moved.controls) : null
            if (!control || control.kind !== "slider") return false
            if (!control.off) control.set(Steps.next(control.value, dir))
            return true
        }
        // ⌥↑ ⌥↓ in Top bar's Items: the item one place on, the pick with it
        function move(dir) {
            const row = shown[index], control = row && !searching && !grid ? Rows.control(row, moved.controls) : null
            if (control && control.move) control.move(dir)
        }

        IpcHandler {
            target: "settings"
            // Not `show`: qs takes that for a command of its own
            function openAt(page: string, row: string): void { win.show(page, row); keys.toList(true) }
        }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            // The pages' rows follow the machine's plugins and hardware
            readonly property bool front: Window.active
            onFrontChanged: if (front) { model.refresh(); moved.read() }
            AppPointer { c: win.look }
            AppKeys {
                id: keys
                app: "settings"
                c: win.look
                sheet: sheet; sidebar: nav; list: win.grid ? walls : list; search: search
                navCount: model.pages.length; navIndex: model.pages.findIndex(p => p.id === win.page)
                onNavPicked: i => win.show(model.pages[i].id, "")
                rows: win.shown; index: win.index; marks: false
                onPicked: i => win.pick(i)
                readonly property int across: win.grid ? walls.columns : 1
                // Among the pictures sideways, on to the next row at its end: from the first one h goes back to the page
                function sideways(d) {
                    if (d < 0 && win.index === 0) return win.leave()
                    win.pick(clamp(win.index + d, count))
                }
                // To the picture above or below; from the last whole row down to the last picture
                function upDown(d) {
                    const to = c.stepFrom(walls, win.index, d * across), row = i => Math.floor(i / across)
                    if (to >= 0 && row(to) <= row(count - 1)) win.pick(clamp(to, count))
                }
                does: ({
                    open: row => win.open(row),
                    move: d => win.grid ? upDown(d) : pass,
                    back: () => win.innerRow ? win.leave() : pass,
                    close: () => win.innerRow && !win.searching ? win.leave() : pass,
                    "delete": () => win.grid && win.shown[win.index]?.own ? ask.visible = true : undefined
                })
                own: ({
                    "←": () => win.grid ? sideways(-1) : win.step(-1) ? undefined : pass,
                    "→": () => win.grid ? sideways(1) : win.step(1) ? undefined : pass,
                    "h": () => win.grid ? sideways(-1) : pass,
                    "l": () => win.grid ? sideways(1) : pass,
                    "⌥↑": () => win.move(-1),
                    "⌥↓": () => win.move(1)
                })
                ownRepeats: ["h", "l", "⌥↑", "⌥↓"]
            }

            NavSidebar {
                id: nav
                visible: keys.navShown
                Layout.preferredWidth: keys.onePane ? -1 : 230
                Layout.fillWidth: keys.onePane
                z: 1
                c: win.look
                pages: model.pages
                page: win.page
                onPicked: i => { win.show(model.pages[i].id, ""); keys.toList() }
            }

            ColumnLayout {
                visible: keys.listShown
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 14
                AppPageHeader {
                    id: header
                    Layout.fillWidth: true
                    c: win.look
                    title: win.searching ? "Search" : win.innerRow ? win.innerRow.title || win.innerRow.name : win.current ? win.current.name : ""
                    subtitleRoom: false
                    indent: win.look.inset + win.look.rowPad        // level with the rows' icons
                    AppHeaderButton { c: win.look; visible: !!win.innerRow && !win.searching; glyph: "arrow-left"; tip: "Back to " + (win.current ? win.current.name : ""); keys: "Esc"; tipAlign: "right"; onClicked: win.leave() }
                    AppHeaderButton { c: win.look; visible: !keys.navShown; glyph: "panel-left"; tip: "Pages"; keys: "Tab"; tipAlign: "right"; onClicked: keys.toSidebar() }
                }
                AppSearchField {
                    id: search
                    Layout.fillWidth: true
                    Layout.leftMargin: header.indent
                    Layout.rightMargin: header.indent
                    Layout.maximumWidth: win.most - 2 * win.look.rowPad
                    c: win.look
                    placeholder: "Search all settings"
                    onEdited: win.index = 0
                    onReturnPressed: win.open(win.searching ? win.shown[win.index] : null)
                }
                WallGrid {
                    id: walls
                    visible: win.grid
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.leftMargin: win.look.inset
                    Layout.rightMargin: win.look.inset
                    c: win.look
                    walls: win.grid ? win.shown : []
                    current: moved.appearance.walls.current
                    index: win.index
                    onPicked: i => { win.index = i; keys.toList(); win.open(win.shown[i]) }
                }
                ListView {
                    id: list
                    visible: !win.grid
                    TouchScroll { view: list }
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.leftMargin: win.look.inset
                    Layout.rightMargin: win.look.inset
                    Layout.maximumWidth: win.most
                    bottomMargin: 18
                    focus: true
                    clip: true
                    model: win.grid ? [] : win.shown
                    currentIndex: win.index
                    delegate: SettingRow {
                        required property var modelData
                        required property int index
                        c: win.look
                        width: list.width
                        row: modelData
                        control: hit ? null : Rows.control(modelData, moved.controls)
                        first: index === 0
                        heading: hit || !first && win.shown[index - 1]?.section === modelData.section ? "" : modelData.section
                        selected: win.index === index
                        active: list.activeFocus
                        onClicked: { win.index = index; keys.toList(); win.open(modelData) }
                        onMuted: { win.index = index; keys.toList(); if (control.toggle && !control.off) control.toggle() }
                    }
                    AppEmpty { anchors.centerIn: parent; c: win.look; visible: win.searching && !win.shown.length; title: "No such setting"; room: list.width }
                }
            }
        }

        ChoiceMenu { id: menu; c: win.look; control: row && win.current ? moved.controls[row] || null : null }
        AppConfirm {
            id: ask
            c: win.look
            visible: false
            readonly property var wall: win.shown[win.index]
            question: "Move " + (wall ? wall.name : "") + " to the trash?"
            action: "Move to trash"
            onAnswered: ok => {
                visible = false
                if (ok && wall && wall.own) moved.appearance.walls.remove(wall.id)
                keys.toList()
            }
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    AppKeep {
        name: "settings"
        state: ({ page: win.page, row: win.searching ? "" : win.inner || win.shown[win.index]?.id || "", search: search.text })
        onLoaded: kept => { if (kept) { search.text = kept.search; win.place(kept.page, kept.row) } }
    }
    AppReload {}
}
