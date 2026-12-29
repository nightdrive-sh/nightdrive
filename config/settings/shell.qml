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
// (Moved.qml), and one with a command opens an app's own settings. This file holds the window together: the page, the
// picked row, the keys.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}
        title: "Settings"
        implicitWidth: 960
        implicitHeight: 680
        color: c.bg
        onClosed: quit()
        // The user's own close: the next start has the page alone
        function quit() { settingsKeep.close(); Qt.quit() }

        AppLook { id: c; compact: win.width < 900 }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        Pages {
            id: model
            onLoaded: {
                if (win.wanted) win.place(win.wanted.page, win.wanted.row, win.wanted.what)
                if (!page(win.page) && pages.length) win.page = pages[0].id
            }
            onErrorChanged: if (error !== "") toast.show(error, { danger: true })
        }
        readonly property int most: 760     // the rows' width: wider, a setting's name and its end would be far apart
        property string page: "appearance"
        property int index: 0
        readonly property var current: model.page(page)
        readonly property bool searching: filter === "" && search.text.trim() !== ""
        // The rows opened into pages of their own inside the page (Top bar's Items, Background), one in another; none: the page itself
        property var trail: []
        readonly property var innerRow: {
            return trail.length && current ? still(trail[trail.length - 1]) : null
        }
        function still(r) { return !r.path ? current.rows.find(x => x.id === r.id) || null : ["page", "view"].includes(Rows.control(r, moved.controls)?.kind) ? r : null }
        // Its row is gone (removed on its own page, or elsewhere), maybe with the one it is in: back to where the last one was
        onInnerRowChanged: if (!innerRow && trail.length) Qt.callLater(() => {
            const gone = current ? trail.findIndex(r => !still(r)) : -1
            if (gone < 0) return
            trail = trail.slice(0, gone + 1)
            leave()
        })
        // A long page's own search (every app), in the place of the one over all settings: its words, "" for none
        readonly property string filter: innerRow ? Rows.control(innerRow, moved.controls)?.filter || "" : ""
        readonly property bool grid: !!innerRow && !searching && Rows.control(innerRow, moved.controls)?.kind === "grid"
        // … or a view that isn't rows at all (Arrange displays, Claude's access): it has the page's place and keys. null: none, or
        // the search's hits are over it
        readonly property var viewed: { const k = innerRow ? Rows.control(innerRow, moved.controls) : null; return k && k.kind === "view" ? k : null }
        readonly property Item view: viewed && !searching ? pane.item : null
        Moved { id: moved; page: win.page; shows: win.visible; inside: win.trail[0]?.id || ""; within: win.trail[1]?.path[0] || ""; onSaid: (text, danger) => toast.show(text, danger ? { danger: true } : undefined) }
        Connections {       // the pictures read: on the one in use, unless the keys have moved already
            target: moved.appearance.walls
            function onDone(first) { if (win.grid && win.index === 0) win.pick(Rows.at(win.shown, target.current)) }
        }

        readonly property var found: searching ? Search.find(model.pages, search.text) : !current ? []
            : grid ? tiles : viewed ? [] : innerRow ? Rows.inside(innerRow, moved.controls, search.text) : Rows.expand(current.rows, moved.controls)
        // Only a real change: the same rows again would draw each anew, and end a slider's drag
        property var shown: []
        property string lost: ""            // the picked row that went by itself, while there is no pick (index -1)
        property string rowsOf: ""          // the page shown is of
        property bool moving: false         // ⌥↑ ⌥↓: the list follows the row
        onFoundChanged: {
            if (JSON.stringify(found) === JSON.stringify(shown)) return
            const was = shown[index], on = was?.id, seen = grid || view ? null : inView(on)
            shown = found
            if (index < 0 && lost !== "") { index = shown.findIndex(r => r.id === lost); return }
            // The pick stays on its row as rows come and go around it (an output found)
            const at = on && !searching ? Rows.follow(shown, was) : -1
            // One that went by itself (a network out of range, a page's row that means nothing now): no pick until it is back or the keys move, as ⏎ would act on
            // another. One taken away (a trashed picture): the next in its place
            if (at < 0 && (was?.comes || current?.rows.some(r => r.id === on)) && !searching && page === rowsOf) { lost = on; index = -1 }
            else index = at >= 0 ? at : Math.max(0, Math.min(shown.length - 1, index))
            rowsOf = page
            if (moving) { moving = false; Qt.callLater(inSight) }
            else if (seen) backInView(seen)
        }
        // New rows start the list from its top: networks found every few seconds would take it from under a reader. A row that
        // shows, the picked one if it does, stays where it was in the window
        function inView(id) {
            const top = list.contentY, shows = i => i && i.y + i.height > top && i.y < top + list.height
            let at = shown.findIndex(r => r.id === id)
            if (!shows(list.itemAtIndex(at))) at = list.indexAt(list.width / 2, top + 30)
            const item = at >= 0 ? list.itemAtIndex(at) : null
            return item && top > list.originY ? { id: shown[at].id, y: item.y - top, page: page, depth: trail.length } : null
        }
        function backInView(was) {
            const at = shown.findIndex(r => r.id === was.id)
            if (at < 0 || was.page !== page || was.depth !== trail.length || searching) return
            list.forceLayout()
            list.positionViewAtIndex(at, ListView.Beginning)
            const item = list.itemAtIndex(at)
            if (item) list.contentY = item.y - was.y
            list.returnToBounds()
        }
        readonly property var tiles: [{ id: "", name: "Add…", glyph: "image-plus" }].concat(moved.appearance.walls.list
            .map(w => ({ id: w.path, name: w.name, thumb: w.thumb, own: w.own })))
        onSearchingChanged: index = 0

        // The page, with that row picked (its first one without): the sidebar, a hit, `settings NAME`
        function show(id, row) { search.text = ""; place(id, row) }
        // Asked for before the pages are read (`settings NAME` starting the window, a reload): then once they are
        property var wanted: null
        // what: opened by its name, so a row that is a view opens too, at that in it ("": as it is)
        function place(id, row, what) {
            wanted = model.pages.length ? null : { page: id, row: row, what: what }
            trail = []
            page = id
            index = row ? Rows.find(shown, row) : 0
            // Not there now, maybe until its page is read: no pick, as ⏎ would act on another, until it comes
            if (index < 0) lost = row
            const it = row && what !== undefined && current ? current.rows.find(r => r.id === row) : null
            if (it && Rows.control(it, moved.controls)?.kind === "view") enter(it, what)
            else Qt.callLater(inSight)
        }
        function inSight() {
            if (grid) walls.positionViewAtIndex(index, GridView.Contain)
            else if (index > 0) list.positionViewAtIndex(index, ListView.Contain)
            else list.positionViewAtBeginning()
        }
        function pick(i) { index = i; inSight() }
        // Into a row's own page, and back to the row
        function enter(row, what) {
            search.text = ""        // before the page changes: what was typed was for the one left
            trail = trail.concat([row])
            index = 0
            if (view) view.show(what || viewed.at || "")
            if (grid) moved.appearance.walls.read()
            Qt.callLater(() => { inSight(); keys.toList() })
        }
        function leave() {
            search.text = ""
            const from = trail[trail.length - 1]
            trail = trail.slice(0, -1)
            index = Rows.at(shown, from.id)
            Qt.callLater(() => { inSight(); keys.toList() })
        }

        function open(row) {
            if (!row) return
            if (searching) { show(row.page, row.row); keys.toList(); return }
            if (grid) { row.id ? moved.appearance.walls.use(row.id) : moved.appearance.walls.add(true); return }
            const control = Rows.control(row, moved.controls)
            if (!control) { if (row.run) Quickshell.execDetached(row.run); return }
            if (control.off) return
            switch (control.kind) {
            case "switch": control.set(!control.on); break
            case "check": if (!control.on) control.pick(); break
            case "slider": if (control.toggle) control.toggle(); break
            case "action": first(control, control.run); break
            case "copy": copy(row, control); break
            case "terminal": first(control, () => Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/terminal",
                "--class", "floating-tui", "--wait", "--"].concat(control.run))); break
            case "text": asking.ask(row.name, control); break
            case "item": remove(); break
            case "choice": menu.show(list.itemAtIndex(index).ground, row); break
            case "page": case "grid": case "view": enter(row)
            }
        }
        function copy(row, control) {
            if (!control.copy) return
            clip.copy(control.copy, control.secret === true)
            toast.show((row.title || row.name) + " copied")
        }
        // ← → on a slider: a step down, up. false: the row isn't one
        function step(dir) {
            const row = shown[index], control = row && !searching && !grid ? Rows.control(row, moved.controls) : null
            if (!control || control.kind !== "slider") return false
            if (control.off) return true
            if (control.step) control.step(dir); else control.set(Steps.next(control.value, dir))
            return true
        }
        // ⌥↑ ⌥↓ in Top bar's Items and Dictation's microphones: the row one place on, the pick with it
        function move(dir) {
            const row = shown[index], control = row && !searching && !grid ? Rows.control(row, moved.controls) : null
            if (control && control.move) { moving = true; control.move(dir) }
        }

        // A question before act(): { question, detail, action, glyph }
        function sure(question, act) { ask.asks = question; ask.act = act; Qt.callLater(() => ask.visible = true) }
        function first(control, act) { if (control.ask) sure(control.ask, act); else act() }
        // d, the row's bin, or ⏎ on one that can only go
        function remove() {
            const row = shown[index], control = row && !searching && !grid ? Rows.control(row, moved.controls) : null
            if (control && control.remove && !control.off) sure(control.remove, control.remove.run)
        }
        function trash(wall) {
            sure({ question: "Move " + wall.name + " to the trash?", action: "Move to trash" }, () => moved.appearance.walls.remove(wall.id))
        }

        IpcHandler {
            target: "settings"
            // Not `show`: qs takes that for a command of its own
            function openAt(page: string, row: string): void { openView(page, row, "") }
            // With what to show in a row's view: an output in Arrange displays, "AREA" or "AREA details" in Claude's access
            function openView(page: string, row: string, what: string): void {
                settingsKeep.drop()
                search.text = ""
                win.place(page, row, what)
                keys.toList()         // not by keys: that would pick the first row in place of one not there
            }
        }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            // The pages' rows follow the machine's plugins and hardware
            readonly property bool front: Window.active
            // One turned off on Apps has its own settings there no more
            Connections { target: Plugins; function onIdsChanged() { model.refresh() } }
            onFrontChanged: if (front) { model.refresh(); moved.read() }
            AppPointer { c: win.look }
            AppKeys {
                id: keys
                app: "settings"
                c: win.look
                sheet: sheet; sidebar: nav; list: win.view ? win.view.list : win.grid ? walls : list; search: search
                navCount: model.pages.length; navIndex: model.pages.findIndex(p => p.id === win.page)
                onNavPicked: i => win.show(model.pages[i].id, "")
                rows: win.view ? win.view.rows : win.shown; index: win.view ? win.view.index : win.index; marks: false
                view: win.view ? null : list
                onPicked: i => win.view ? win.view.pick(i) : win.pick(i)
                readonly property int across: win.grid ? walls.columns : 1
                // Among the pictures sideways, along the row only: from its first one back to the page, as ← goes back elsewhere.
                // A held key stops there, as it would run on out of the page
                function sideways(d) {
                    const column = win.index % across
                    if (d < 0 && column <= 0) return held ? undefined : win.leave()
                    if (d < 0 || column < across - 1) win.pick(clamp(win.index + d, count))
                }
                // To the picture above or below; from the last whole row down to the last picture
                function upDown(d) {
                    const to = c.stepFrom(walls, win.index, d * across), row = i => Math.floor(i / across)
                    if (to >= 0 && row(to) <= row(count - 1)) win.pick(clamp(to, count))
                }
                navDoes: ({ quit: () => win.quit() })
                does: ({
                    quit: () => win.quit(),
                    open: row => win.view ? win.view.open() : win.open(row),
                    copy: () => {
                        const row = win.view || win.searching || win.grid ? null : win.shown[win.index], control = row && Rows.control(row, moved.controls)
                        return control && control.kind === "copy" ? win.copy(row, control) : pass
                    },
                    move: d => win.grid ? upDown(d) : pass,
                    back: () => win.innerRow ? win.leave() : pass,
                    close: () => win.innerRow && search.text === "" ? win.leave() : pass,
                    "delete": () => !win.grid ? win.view ? pass : win.remove() : win.shown[win.index]?.own ? win.trash(win.shown[win.index]) : undefined
                })
                own: Object.assign({
                    "←": () => win.grid ? sideways(-1) : win.step(-1) ? undefined : pass,
                    "→": () => win.grid ? sideways(1) : win.step(1) ? undefined : pass,
                    "h": () => win.grid ? sideways(-1) : pass,
                    "l": () => win.grid ? sideways(1) : pass,
                    "⌥↑": () => win.move(-1),
                    "⌥↓": () => win.move(1)
                }, win.view ? win.view.own : {})
                ownRepeats: ["h", "l", "⌥↑", "⌥↓"].concat(win.view ? win.view.ownRepeats : [])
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
                    title: win.searching ? "Search" : win.innerRow ? win.innerRow.title || Rows.control(win.innerRow, moved.controls)?.name || win.innerRow.name : win.current ? win.current.name : ""
                    subtitleRoom: false
                    indent: win.look.inset + win.look.rowPad        // level with the rows' icons
                    back: !!win.innerRow && !win.searching
                    backTip: "Back to " + (win.trail.length > 1 ? win.trail[win.trail.length - 2].name : win.current ? win.current.name : "")
                    onBackClicked: win.leave()
                    AppHeaderButton { c: win.look; visible: !keys.navShown; glyph: "panel-left"; tip: "Pages"; keys: "Tab"; tipAlign: "right"; onClicked: keys.toSidebar() }
                }
                AppSearchField {
                    id: search
                    Layout.fillWidth: true
                    Layout.leftMargin: header.indent
                    Layout.rightMargin: header.indent
                    Layout.maximumWidth: win.most - 2 * win.look.rowPad
                    c: win.look
                    placeholder: win.filter || "Search all settings"
                    onEdited: win.pick(0)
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
                ViewPane {
                    id: pane
                    visible: win.view !== null
                    name: win.viewed ? win.viewed.view : ""
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.leftMargin: header.indent - (name === "displays" ? 0 : win.look.rowPad)
                    Layout.rightMargin: Layout.leftMargin
                    Layout.bottomMargin: 14
                    Layout.maximumWidth: name === "access" ? win.most : -1
                    c: win.look
                    shows: win.visible
                    behind: content
                    over: win.contentItem
                    onSaid: (text, danger) => toast.show(text, danger ? { danger: true } : undefined)
                    onLeaving: win.leave()
                }
                ListView {
                    id: list
                    visible: !win.grid && !win.view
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
                    highlightFollowsCurrentItem: false      // pick() scrolls to it: a pick that moves by itself doesn't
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
                        onBinned: { win.index = index; keys.toList(); win.remove() }
                    }
                    AppEmpty { anchors.centerIn: parent; c: win.look; visible: (win.searching || win.filter !== "" && search.text !== "") && !win.shown.length; title: win.searching ? "No such setting" : "Nothing matches"; room: list.width }
                }
            }
        }

        // The menu gives the keys back to what had them, a row that is gone when the pick changed the rows (an app left out)
        ChoiceMenu { id: menu; onClosed: Qt.callLater(keys.toList); c: win.look; control: row ? Rows.control(row, moved.controls) : null; onAsked: (question, act) => win.sure(question, act) }
        AppConfirm {
            id: ask
            c: win.look
            visible: false
            property var asks: ({})
            property var act: null
            question: asks.question || ""
            detail: asks.detail || ""
            action: asks.action || ""
            glyph: asks.glyph || "trash-2"
            onAnswered: ok => {
                visible = false
                if (ok) act()
                keys.toList()
            }
        }
        TextPanel { id: asking; c: win.look; behind: content; onClosed: keys.toList() }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.of(win.viewed ? win.viewed.view : "") }
        AppToast { id: toast; c: win.look }
        // Out of a row's own page, as its header's arrow (#6210)
        AppMouseNav { enabled: content.enabled && !ask.visible && !win.view?.menuShown; canBack: !!win.innerRow && !win.searching; onBack: if (canBack) win.leave() }
        ClipCopy { id: clip }
    }

    // Where it is, over a restart, an update and a crash (#5906)
    SettingsKeep { id: settingsKeep; win: win; model: model; controls: moved.controls; search: search; keys: keys; list: list; walls: walls }
    // `settings restart` (kit/app.sh) asks this first: the place is written, and comes back whole
    IpcHandler { target: "leave"; function quit(): void { settingsKeep.leave(); Qt.quit() } }
    AppReload {}
}
