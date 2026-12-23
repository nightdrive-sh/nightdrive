import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Search.js" as Search

// Settings (#1833, docs/settings.md): the pages in the sidebar, the picked one's settings beside it, and a search over them
// all. The pages and their rows are pages/*.json, read by lib/pages.py. A setting whose page hasn't moved here from the
// launcher yet opens there. This file holds the window together: the page, the picked row, the keys.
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
        readonly property var shown: searching ? Search.find(model.pages, search.text) : current ? current.rows : []
        onShownChanged: index = Math.max(0, Math.min(shown.length - 1, index))
        onSearchingChanged: index = 0

        // The page, with that row picked (its first one without): the sidebar, a hit, `settings NAME`
        function show(id, row) { search.text = ""; place(id, row) }
        // Asked for before the pages are read (`settings NAME` starting the window, a reload): then once they are
        property var wanted: null
        function place(id, row) {
            wanted = model.pages.length ? null : { page: id, row: row }
            page = id
            index = Math.max(0, shown.findIndex(r => r.id === row))
            Qt.callLater(() => { if (index) list.positionViewAtIndex(index, ListView.Contain); else list.positionViewAtBeginning() })
        }
        function open(row) {
            if (!row) return
            if (searching) { show(row.page, row.row); keys.toList(true) }
            else Quickshell.execDetached(row.run || ["qs", "ipc", "call", "launcher", "openLevel", row.level])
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
            onFrontChanged: if (front) model.refresh()
            AppPointer { c: win.look }
            AppKeys {
                id: keys
                app: "settings"
                c: win.look
                sheet: sheet; sidebar: nav; list: list; search: search
                navCount: model.pages.length; navIndex: model.pages.findIndex(p => p.id === win.page)
                onNavPicked: i => win.show(model.pages[i].id, "")
                rows: win.shown; index: win.index; marks: false
                onPicked: i => { win.index = i; list.positionViewAtIndex(i, ListView.Contain) }
                does: ({ open: row => win.open(row) })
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
                    title: win.searching ? "Search" : win.current ? win.current.name : ""
                    subtitleRoom: false
                    indent: win.look.inset + win.look.rowPad        // level with the rows' icons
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
                ListView {
                    id: list
                    TouchScroll { view: list }
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.leftMargin: win.look.inset
                    Layout.rightMargin: win.look.inset
                    Layout.maximumWidth: win.most
                    bottomMargin: 18
                    focus: true
                    clip: true
                    model: win.shown
                    currentIndex: win.index
                    delegate: SettingRow {
                        required property var modelData
                        required property int index
                        c: win.look
                        width: list.width
                        row: modelData
                        first: index === 0
                        heading: hit || !first && win.shown[index - 1]?.section === modelData.section ? "" : modelData.section
                        selected: win.index === index
                        active: list.activeFocus
                        onClicked: { win.index = index; keys.toList(); win.open(modelData) }
                    }
                    AppEmpty { anchors.centerIn: parent; c: win.look; visible: win.searching && !win.shown.length; title: "No such setting"; room: list.width }
                }
            }
        }

        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    AppKeep {
        name: "settings"
        state: ({ page: win.page, row: win.searching ? "" : win.shown[win.index]?.id || "", search: search.text })
        onLoaded: kept => { if (kept) { search.text = kept.search; win.place(kept.page, kept.row) } }
    }
    AppReload {}
}
